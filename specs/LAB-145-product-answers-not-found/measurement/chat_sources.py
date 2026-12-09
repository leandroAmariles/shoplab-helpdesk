"""What the chat hands to the model for each question, without generating the answer.

Sends every question to POST /api/chat and closes the stream as soon as the `sources` event arrives, so no text is
generated. Records the origin (product, document or none) and the titles of the sources.

Run: python chat_sources.py <base-url> <questions.jsonl> <output.json> [more questions.jsonl ...]
"""
import http.client
import json
import pathlib
import sys
import urllib.parse


def sources_of(base_url, question):
    parsed = urllib.parse.urlparse(base_url)
    connection = http.client.HTTPConnection(parsed.hostname, parsed.port, timeout=120)
    try:
        connection.request("POST", "/api/chat", body=json.dumps({"message": question}).encode(),
                           headers={"Content-Type": "application/json", "Accept": "text/event-stream"})
        response = connection.getresponse()
        event = None
        while True:
            line = response.readline()
            if not line:
                return []
            line = line.decode("utf-8").rstrip()
            if line.startswith("event:"):
                event = line[6:].strip()
            elif line.startswith("data:"):
                if event == "sources":
                    return json.loads(line[5:])["sources"]
                if event in ("token", "done", "error"):
                    return []
    finally:
        connection.close()


def summarize(sources):
    if not sources:
        return {"origin": "none", "titles": []}
    products = [s for s in sources if s["text"].startswith("Producto de catálogo")]
    origin = "product" if len(products) == len(sources) else "document" if not products else "mixed"
    return {"origin": origin, "titles": [s["title"] for s in sources]}


if __name__ == "__main__":
    base_url, output = sys.argv[1], sys.argv[3]
    result = {}
    for path in [sys.argv[2], *sys.argv[4:]]:
        for line in pathlib.Path(path).read_text(encoding="utf-8").splitlines():
            if line.strip():
                row = json.loads(line)
                result[row["id"]] = summarize(sources_of(base_url, row["question"]))
    pathlib.Path(output).write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
    print(len(result), "preguntas")
