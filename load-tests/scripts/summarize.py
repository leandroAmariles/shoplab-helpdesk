"""Helpers of run-chat-load.sh (LAB-97): Prometheus snapshots, summary.json and report.md. Standard library only."""

import json
import os
import platform
import subprocess
import sys
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

SPEND = 'litellm_spend_metric_total{api_key_alias=~"chat-.*"}'
TOKENS = {
    "input": "litellm_input_tokens_metric_total",
    "output": "litellm_output_tokens_metric_total",
    "total": "litellm_total_tokens_metric_total",
}
REFERENCE_TURNS = 3


def query(prometheus, expression):
    url = f"{prometheus.rstrip('/')}/api/v1/query?{urllib.parse.urlencode({'query': expression})}"
    with urllib.request.urlopen(url, timeout=15) as response:
        return json.load(response)["data"]["result"]


def scalar(prometheus, expression):
    result = query(prometheus, expression)
    return float(result[0]["value"][1]) if result else None


def snapshot(prometheus, window_seconds=None):
    spend = scalar(prometheus, f"sum({SPEND})")
    tokens = {
        name: scalar(prometheus, f'sum({metric}{{api_key_alias=~"chat-.*"}})') or 0
        for name, metric in TOKENS.items()
    }
    resets = 0
    if window_seconds:
        resets = scalar(prometheus, f"sum(resets({SPEND}[{int(window_seconds)}s]))") or 0
    return {"spend": spend or 0.0, "absent": spend is None, "tokens": tokens, "resets": resets}


def check_targets(prometheus):
    """Fails unless gateway, chat-service and litellm are all being scraped and up."""
    up = {}
    for series in query(prometheus, 'up{job=~"gateway|chat-service|litellm"}'):
        job = series["metric"]["job"]
        up[job] = up.get(job, True) and series["value"][1] == "1"
    down = [job for job in ("gateway", "chat-service", "litellm") if not up.get(job)]
    if down:
        sys.exit(f"Prometheus no tiene en UP: {', '.join(down)}")


def run(command):
    try:
        done = subprocess.run(command, capture_output=True, text=True, timeout=20, check=True)
        return done.stdout.strip() or None
    except (OSError, subprocess.SubprocessError):
        return None


def hardware():
    cpu, ram = None, None
    if platform.system() == "Windows":
        shell = ["powershell", "-NoProfile", "-Command"]
        cpu = run(shell + ["(Get-CimInstance Win32_Processor).Name"])
        total = run(shell + ["(Get-CimInstance Win32_ComputerSystem).TotalPhysicalMemory"])
        ram = round(int(total) / 1024**3, 1) if total else None
    elif platform.system() == "Darwin":
        cpu = run(["sysctl", "-n", "machdep.cpu.brand_string"])
        total = run(["sysctl", "-n", "hw.memsize"])
        ram = round(int(total) / 1024**3, 1) if total else None
    else:
        for line in Path("/proc/cpuinfo").read_text().splitlines():
            if line.startswith("model name"):
                cpu = line.split(":", 1)[1].strip()
                break
        ram = round(os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / 1024**3, 1)
    gpu = run(["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader"])
    docker = run(["docker", "info", "--format", "{{.NCPU}} {{.MemTotal}}"])
    cpus, memory = (docker.split() + [None, None])[:2] if docker else (None, None)
    return {
        "hostCpu": cpu or "unknown",
        "hostRamGb": ram,
        "gpu": gpu or "none",
        "dockerCpus": int(cpus) if cpus else None,
        "dockerMemGb": round(int(memory) / 1024**3, 1) if memory else None,
    }


def deployment(mode):
    """Image and persistence mode of chat-service; 'unknown' when they cannot be read."""
    image, persistence = None, None
    if mode == "cluster":
        # The kubeconfig of the dev cluster wins over KUBECONFIG, which may point at unrelated clusters.
        kubeconfig = Path(os.environ.get("INFRA_DIR", "../shoplab-infra")) / "terraform/envs/dev/kubeconfig.yaml"
        kubectl = ["kubectl", "-n", "shoplab-dev"]
        if kubeconfig.is_file():
            kubectl += ["--kubeconfig", str(kubeconfig)]
        raw = run(kubectl + ["get", "deploy", "chat-service", "-o", "json"])
        if raw:
            container = json.loads(raw)["spec"]["template"]["spec"]["containers"][0]
            image = container.get("image")
            env = {item["name"]: item.get("value") for item in container.get("env", [])}
            for source in container.get("envFrom", []):
                name = source.get("configMapRef", {}).get("name")
                data = run(kubectl + ["get", "cm", name, "-o", "json"]) if name else None
                if data:
                    env = {**json.loads(data).get("data", {}), **env}
            persistence = env.get("SHOPLAB_PERSISTENCE_MODE")
    else:
        image = run(["docker", "inspect", "shoplab-chat-service-1", "--format", "{{if .State.Running}}{{.Config.Image}}{{end}}"])
    return image or "unknown", persistence or "unknown"


def models(prometheus, window_seconds):
    """Models that served requests during the run, so a fallback shows up and older traffic does not."""
    found = {"chat": set(), "embeddings": set()}
    try:
        used = f"sum by (model, requested_model) (increase(litellm_spend_metric_total[{int(window_seconds)}s])) > 0"
        for series in query(prometheus, used):
            requested = series["metric"].get("requested_model", "")
            kind = "embeddings" if requested == "embeddings" else "chat" if requested.startswith("chat") else None
            if kind:
                found[kind].add(series["metric"].get("model", "unknown"))
    except (OSError, ValueError, KeyError):
        pass
    return tuple(", ".join(sorted(found[kind])) or "unknown" for kind in ("chat", "embeddings"))


def percentile(values, fraction):
    """Linear interpolation, the same as k6."""
    ordered = sorted(values)
    if not ordered:
        return None
    position = (len(ordered) - 1) * fraction
    low = int(position)
    high = min(low + 1, len(ordered) - 1)
    return ordered[low] + (ordered[high] - ordered[low]) * (position - low)


def by_step(points_file):
    """Per ramp step (virtual users) figures, from the raw points of `k6 run --out json`."""
    steps = {}
    with open(points_file, encoding="utf-8") as lines:
        for line in lines:
            point = json.loads(line)
            if point.get("type") != "Point":
                continue
            step = point["data"].get("tags", {}).get("step")
            if step and point["metric"].startswith("chat_"):
                steps.setdefault(step, {}).setdefault(point["metric"], []).append(point["data"]["value"])
    rows = []
    for step in sorted(steps, key=int):
        metrics = steps[step]
        errors = metrics.get("chat_error_rate", [])
        row = {"vus": int(step), "turnsTotal": len(errors), "turnsCompleted": len(metrics.get("chat_turns_completed", []))}
        row["errorRate"] = sum(errors) / len(errors) if errors else None
        for key, metric in (("ttftMs", "chat_ttft_ms"), ("turnDurationMs", "chat_turn_duration_ms")):
            values = metrics.get(metric, [])
            row[key] = {"p50": percentile(values, 0.5), "p95": percentile(values, 0.95)}
        rows.append(row)
    return rows


def trend(metrics, name):
    values = metrics.get(name, {}).get("values", {})
    return {key: values.get(source) for key, source in (("p50", "p(50)"), ("p95", "p(95)"), ("p99", "p(99)"), ("max", "max"))}


def count(metrics, name):
    return int(metrics.get(name, {}).get("values", {}).get("count", 0))


def evaluate(target, actual, limit):
    return {"target": target, "actual": actual, "pass": None if actual is None else actual <= limit}


def cost_block(before, after, completed, conversations, multi_turn, scrape_wait):
    cost = {
        "source": f"prometheus:{SPEND}",
        "valid": False,
        "warning": None,
        "initialSeriesAbsent": bool(before and before["absent"]),
        "includesConcurrentChatTraffic": True,
        "scrapeWaitSeconds": scrape_wait,
        "spendBeforeUsd": before["spend"] if before else None,
        "spendAfterUsd": after["spend"] if after else None,
        "runTotalUsd": None,
        "perTurnUsd": None,
        "perConversationUsd": None,
        "referenceTurnsPerConversation": REFERENCE_TURNS,
        "tokensDelta": None,
    }
    if not before or not after:
        cost["warning"] = "prometheus_unavailable"
    elif after["spend"] < before["spend"] or after["resets"] > 0:
        cost["warning"] = "counter_reset_detected"
    else:
        total = after["spend"] - before["spend"]
        cost["tokensDelta"] = {name: int(after["tokens"][name] - before["tokens"][name]) for name in TOKENS}
        cost["runTotalUsd"] = total
        if completed and total <= 0:
            # Every completed turn that reached the model spends something: zero means nothing was scraped.
            cost["warning"] = "no_spend_recorded"
        else:
            cost["valid"] = True
            if completed:
                cost["perTurnUsd"] = total / completed
                cost["perConversationUsd"] = cost["perTurnUsd"] * REFERENCE_TURNS
            if multi_turn and conversations:
                cost["perConversationUsd"] = total / conversations
    return cost


def load_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8")) if path and Path(path).is_file() else None


def build_summary(run_dir):
    env = os.environ
    profile = env["LOAD_PROFILE"]
    mode = env["LOAD_TARGET"]
    k6_exit = int(env["K6_EXIT"])
    interrupted = env.get("INTERRUPTED") == "1"
    raw = load_json(run_dir / "k6-raw-summary.json")
    metrics = raw.get("metrics", {}) if raw else {}
    duration_s = raw.get("state", {}).get("testRunDurationMs", 0) / 1000 if raw else 0

    error_values = metrics.get("chat_error_rate", {}).get("values", {})
    total = int(error_values.get("passes", 0) + error_values.get("fails", 0))
    completed = count(metrics, "chat_turns_completed")
    conversations = count(metrics, "chat_conversations")
    error_rate = error_values.get("rate") if total else None
    budget = count(metrics, "chat_budget_exceeded_errors")

    cost = cost_block(
        load_json(env.get("SNAPSHOT_BEFORE")),
        load_json(env.get("SNAPSHOT_AFTER")),
        completed,
        conversations,
        profile == "multi-turn",
        int(env["PROM_SCRAPE_WAIT_SECONDS"]),
    )

    broken = [
        name
        for name, metric in metrics.items()
        if any(not result.get("ok", True) for result in metric.get("thresholds", {}).values())
    ]
    reason = None
    if interrupted:
        reason = "interrupted"
    elif k6_exit != 0:
        reason = f"threshold:{','.join(broken)}" if broken else f"k6_exit_{k6_exit}"

    ttft = trend(metrics, "chat_ttft_ms")
    turn = trend(metrics, "chat_turn_duration_ms")
    slos = {
        "ttft_p95": evaluate("<= 4000 ms", ttft["p95"], 4000),
        "turn_latency_p95": evaluate("<= 20000 ms", turn["p95"], 20000),
        "error_rate": evaluate("<= 0.02", error_rate, 0.02),
        "cost_per_conversation": evaluate("<= 0.005 USD", cost["perConversationUsd"], 0.005),
    }
    passes = [slo["pass"] for slo in slos.values()]
    overall = False if False in passes or reason else None if None in passes else True

    prometheus = env["PROMETHEUS_URL"]
    chat_model, embed_model = models(prometheus, duration_s + 2 * int(env["PROM_SCRAPE_WAIT_SECONDS"]) + 60)
    image, persistence = deployment(mode)
    duration = {
        "smoke": "5 turns",
        "baseline": env.get("BASELINE_DURATION", "5m"),
        "ramp": "2m per step",
        "multi-turn": env.get("MULTI_TURN_DURATION", "5m"),
    }[profile]
    max_vus = {"smoke": 1, "baseline": int(env.get("BASELINE_VUS", 2)), "ramp": int(env.get("MAX_VUS", 6))}.get(profile, 2)

    summary = {
        "schemaVersion": "1.0",
        "runId": env["RUN_ID"],
        "timestampUtc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "profile": profile,
        "target": {"mode": mode, "baseUrl": env["CHAT_BASE_URL"], "prometheusUrl": prometheus},
        "environment": {
            **hardware(),
            "chatModel": chat_model,
            "embedModel": embed_model,
            "persistenceMode": persistence,
            "chatServiceImage": image,
            "k6Image": env["K6_VERSION_USED"],
        },
        "loadConfig": {
            "maxVus": max_vus,
            "duration": duration,
            "turnsPerConversation": REFERENCE_TURNS if profile == "multi-turn" else 1,
            "stateless": profile != "multi-turn",
            "cleanupApplied": env.get("CLEANUP_APPLIED") == "1",
            "promScrapeWaitSeconds": int(env["PROM_SCRAPE_WAIT_SECONDS"]),
        },
        "metrics": {
            "turnsTotal": total,
            "turnsCompleted": completed,
            "conversationsTotal": conversations,
            "throughputTurnsPerMin": round(completed * 60 / duration_s, 2) if duration_s else None,
            "ttftMs": ttft,
            "turnDurationMs": turn,
            "errorRate": error_rate,
            "sseMidstreamErrors": count(metrics, "chat_sse_midstream_errors"),
            "budgetExceededErrors": budget,
            "noContextTurns": count(metrics, "chat_no_context_turns"),
            "cost": cost,
        },
        "sloEvaluation": {**slos, "overallPass": overall, "aborted": reason is not None, "abortReason": reason},
    }
    points = run_dir / "k6-points.json"
    if points.is_file():
        summary["metrics"]["byStep"] = by_step(points)
        points.unlink()
    return summary


def show(value, scale=1.0, digits=2):
    return "—" if value is None else f"{value * scale:.{digits}f}"


def render_report(summary):
    metrics, slos, cost = summary["metrics"], summary["sloEvaluation"], summary["metrics"]["cost"]
    environment = summary["environment"]
    verdict = {True: "cumple", False: "NO cumple", None: "sin dato"}
    lines = [f"# Prueba de carga del chat — {summary['runId']}", ""]
    if slos["aborted"]:
        lines += [f"> **Corrida abortada** (`aborted: true`): {slos['abortReason']}", ""]
    lines += [
        f"- Perfil `{summary['profile']}` contra `{summary['target']['mode']}` ({summary['target']['baseUrl']})",
        f"- Hardware: {environment['hostCpu']}; {environment['hostRamGb']} GB; GPU: {environment['gpu']}; "
        f"Docker {environment['dockerCpus']} CPU / {environment['dockerMemGb']} GB",
        f"- Modelos: chat `{environment['chatModel']}`, embeddings `{environment['embedModel']}`",
        f"- chat-service `{environment['chatServiceImage']}`, persistencia `{environment['persistenceMode']}`, "
        f"k6 `{environment['k6Image']}`",
        "",
        "## SLOs",
        "",
        "| SLO | Objetivo | Medido | Resultado |",
        "| --- | --- | --- | --- |",
    ]
    for name in ("ttft_p95", "turn_latency_p95", "error_rate", "cost_per_conversation"):
        slo = slos[name]
        digits = 5 if name in ("cost_per_conversation", "error_rate") else 0
        lines.append(f"| `{name}` | {slo['target']} | {show(slo['actual'], digits=digits)} | {verdict[slo['pass']]} |")
    lines += [
        "",
        "## Métricas",
        "",
        f"- Turnos: {metrics['turnsCompleted']} completados de {metrics['turnsTotal']} "
        f"({show(metrics['throughputTurnsPerMin'])} por minuto); conversaciones: {metrics['conversationsTotal']}",
        f"- TTFT p50/p95/p99 (ms): {show(metrics['ttftMs']['p50'], digits=0)} / "
        f"{show(metrics['ttftMs']['p95'], digits=0)} / {show(metrics['ttftMs']['p99'], digits=0)}",
        f"- Turno p50/p95/p99 (ms): {show(metrics['turnDurationMs']['p50'], digits=0)} / "
        f"{show(metrics['turnDurationMs']['p95'], digits=0)} / {show(metrics['turnDurationMs']['p99'], digits=0)}",
        f"- Errores a mitad del stream: {metrics['sseMidstreamErrors']}; presupuesto agotado: "
        f"{metrics['budgetExceededErrors']}; preguntas sin fuentes: {metrics['noContextTurns']}",
        "",
    ]
    if metrics.get("byStep"):
        lines += ["## Rampa por escalón", "", "| VUs | Turnos | Errores | TTFT p50/p95 (ms) | Turno p50/p95 (ms) |",
                  "| --- | --- | --- | --- | --- |"]
        for row in metrics["byStep"]:
            lines.append(
                f"| {row['vus']} | {row['turnsCompleted']}/{row['turnsTotal']} | {show(row['errorRate'], digits=3)} "
                f"| {show(row['ttftMs']['p50'], digits=0)} / {show(row['ttftMs']['p95'], digits=0)} "
                f"| {show(row['turnDurationMs']['p50'], digits=0)} / {show(row['turnDurationMs']['p95'], digits=0)} |"
            )
        lines.append("")
    lines += [
        "## Coste de referencia",
        "",
        f"- Válido: {'sí' if cost['valid'] else 'no (' + str(cost['warning']) + ')'}",
        f"- Total de la ventana: {show(cost['runTotalUsd'], digits=6)} USD; por turno: "
        f"{show(cost['perTurnUsd'], digits=6)}; por conversación: {show(cost['perConversationUsd'], digits=6)}",
        "- El delta de Prometheus incluye cualquier otro tráfico `chat-*` simultáneo. Precios de referencia, no dinero real.",
        "",
    ]
    return "\n".join(lines)


def main(argv):
    command = argv[0]
    if command == "snapshot":
        print(json.dumps(snapshot(argv[1], argv[2] if len(argv) > 2 else None)))
    elif command == "targets":
        check_targets(argv[1])
    elif command == "report":
        run_dir = Path(argv[1])
        summary = build_summary(run_dir)
        (run_dir / "summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        (run_dir / "report.md").write_text(render_report(summary), encoding="utf-8")
        if summary["sloEvaluation"]["aborted"]:
            print(f"Corrida abortada: {summary['sloEvaluation']['abortReason']}", file=sys.stderr)
    else:
        sys.exit(f"orden desconocida: {command}")


if __name__ == "__main__":
    main(sys.argv[1:])
