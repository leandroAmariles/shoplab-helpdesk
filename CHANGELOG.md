# Changelog

## [0.41.0](https://github.com/leandroAmariles/shoplab-helpdesk/compare/v0.40.1...v0.41.0) (2026-12-29)


### Features

* **compose:** [LAB-138] wire R2DBC_URL for retrieval-service and record validation ([#269](https://github.com/leandroAmariles/shoplab-helpdesk/issues/269)) ([fc366fa](https://github.com/leandroAmariles/shoplab-helpdesk/commit/fc366fa66fdf20c43d93965d7764164d86dfab30))
* **compose:** [LAB-139] update retrieval-service image, record LAB-28 metrics and validation ([#279](https://github.com/leandroAmariles/shoplab-helpdesk/issues/279)) ([b5ab8d0](https://github.com/leandroAmariles/shoplab-helpdesk/commit/b5ab8d0b572e9ed6fec07871285a215fd0633b43))
* **observability:** [LAB-97] add chat SLO dashboard, k6 load suite and capacity docs ([#273](https://github.com/leandroAmariles/shoplab-helpdesk/issues/273)) ([8140443](https://github.com/leandroAmariles/shoplab-helpdesk/commit/81404432130ef792e64d28033451bf6f3bba300a))

## [0.40.1](https://github.com/leandroAmariles/shoplab-helpdesk/compare/v0.40.0...v0.40.1) (2026-12-29)


### Bug Fixes

* **compose:** [LAB-65] align chat-service with dev (v0.6.0) ([#261](https://github.com/leandroAmariles/shoplab-helpdesk/issues/261)) ([760ea61](https://github.com/leandroAmariles/shoplab-helpdesk/commit/760ea619171f0ab42fc176038d2f30027ae0c810))
* **deps:** [LAB-76] upgrade pypdf to 7.4.2 (CVE-2026-150312) ([#267](https://github.com/leandroAmariles/shoplab-helpdesk/issues/267)) ([afa20fd](https://github.com/leandroAmariles/shoplab-helpdesk/commit/afa20fde8f0ae949b363d96904e1737c9e331e79))

## [0.40.0](https://github.com/leandroAmariles/shoplab-helpdesk/compare/v0.39.0...v0.40.0) (2026-12-22)


### Features

* **observability:** [LAB-65] health and LLM cost dashboards ([#259](https://github.com/leandroAmariles/shoplab-helpdesk/issues/259)) ([333cd1f](https://github.com/leandroAmariles/shoplab-helpdesk/commit/333cd1f088e8ab2dd086ca1bf22dd4ecdc27889f))

## [0.39.0](https://github.com/leandroAmariles/shoplab-helpdesk/compare/v0.38.0...v0.39.0) (2026-12-19)


### Features

* **observability:** [LAB-134] add the R2DBC pool panel and document the service persistence ([#253](https://github.com/leandroAmariles/shoplab-helpdesk/issues/253)) ([d693cff](https://github.com/leandroAmariles/shoplab-helpdesk/commit/d693cff684b1552a0cd6dfa2be591c34ecaef5d7))

## [0.38.0](https://github.com/leandroAmariles/shoplab-helpdesk/compare/v0.37.0...v0.38.0) (2026-12-13)


### Features

* **infra:** [LAB-121] specify the intent classifier routing and add the intent-compare target ([#245](https://github.com/leandroAmariles/shoplab-helpdesk/issues/245)) ([3675d4d](https://github.com/leandroAmariles/shoplab-helpdesk/commit/3675d4d91d294161d0001c059abcdd57a227cdec))

## [0.37.0](https://github.com/leandroAmariles/shoplab-helpdesk/compare/v0.36.2...v0.37.0) (2026-12-09)


### Features

* **rerank:** [LAB-38] add the cross-encoder reranking spec, ADR and local profile ([#241](https://github.com/leandroAmariles/shoplab-helpdesk/issues/241)) ([9e1a2a6](https://github.com/leandroAmariles/shoplab-helpdesk/commit/9e1a2a6fcbd2ae064b55a89c7006b31c1e96f78c))

## [0.36.2](https://github.com/leandroAmariles/shoplab-helpdesk/compare/v0.36.1...v0.36.2) (2026-12-07)


### Bug Fixes

* **infra:** [LAB-157] run in compose the versions that dev runs ([#231](https://github.com/leandroAmariles/shoplab-helpdesk/issues/231)) ([bdbe5a3](https://github.com/leandroAmariles/shoplab-helpdesk/commit/bdbe5a37fee41784be2fdf681008f99e08245220))

## [0.36.1](https://github.com/leandroAmariles/shoplab-helpdesk/compare/v0.36.0...v0.36.1) (2026-12-07)


### Bug Fixes

* **repo:** [LAB-143] ignore private key files in the versioned gitignore ([#218](https://github.com/leandroAmariles/shoplab-helpdesk/issues/218)) ([b330067](https://github.com/leandroAmariles/shoplab-helpdesk/commit/b330067f516741634402fab68c2aac9112aafd06))

## [0.36.0](https://github.com/leandroAmariles/shoplab-helpdesk/compare/v0.35.0...v0.36.0) (2026-12-07)


### Features

* **ml:** [LAB-120] run the intent inference service next to MLflow ([#216](https://github.com/leandroAmariles/shoplab-helpdesk/issues/216)) ([b868283](https://github.com/leandroAmariles/shoplab-helpdesk/commit/b868283343852c5618bc31bf43b82ca5f3fbbbbb))

## [0.35.0](https://github.com/leandroAmariles/shoplab-helpdesk/compare/v0.34.0...v0.35.0) (2026-12-02)


### Features

* **ml:** [LAB-119] experiment tracking and model registry with MLflow ([#212](https://github.com/leandroAmariles/shoplab-helpdesk/issues/212)) ([535b421](https://github.com/leandroAmariles/shoplab-helpdesk/commit/535b421cf9d6ffb3f292d2a5857e0086c9fe1c5e))

## [0.34.0](https://github.com/leandroAmariles/shoplab-helpdesk/compare/v0.33.0...v0.34.0) (2026-12-02)


### Features

* **ml:** [LAB-119] MLflow experiment tracking and model registry ([#210](https://github.com/leandroAmariles/shoplab-helpdesk/issues/210)) ([c7b9744](https://github.com/leandroAmariles/shoplab-helpdesk/commit/c7b9744b9ab4e88abbea454cb64e04f24a927dbb))

## [0.33.0](https://github.com/leandroAmariles/shoplab-helpdesk/compare/v0.32.0...v0.33.0) (2026-12-01)


### Features

* **retrieval:** [LAB-34] spec, compose config and docs for product search ([#207](https://github.com/leandroAmariles/shoplab-helpdesk/issues/207)) ([2fcf7ce](https://github.com/leandroAmariles/shoplab-helpdesk/commit/2fcf7ce4464895e0049173cf45c6a350d6f457f0))

## [0.32.0](https://github.com/leandroAmariles/shoplab-helpdesk/compare/v0.31.0...v0.32.0) (2026-11-26)


### Features

* **infra:** [LAB-113] run catalog-service in the local stack ([#203](https://github.com/leandroAmariles/shoplab-helpdesk/issues/203)) ([6d6c5d3](https://github.com/leandroAmariles/shoplab-helpdesk/commit/6d6c5d3b0932dc98c6cabd4aac0cf5246a7fd174))

## [0.31.0](https://github.com/leandroAmariles/shoplab-helpdesk/compare/v0.30.0...v0.31.0) (2026-11-26)


### Features

* **eval:** [LAB-59] prepare chat-service extraction (Release A: eval HTTP client and local infra) ([#190](https://github.com/leandroAmariles/shoplab-helpdesk/issues/190)) ([33dcd72](https://github.com/leandroAmariles/shoplab-helpdesk/commit/33dcd723aa457266c2cc8bde907f85a966c8f825))

## [0.30.0](https://github.com/leandroAmariles/shoplab-helpdesk/compare/v0.29.0...v0.30.0) (2026-11-26)


### Features

* **chat:** [LAB-129] retirar el módulo retrieval ([#186](https://github.com/leandroAmariles/shoplab-helpdesk/issues/186)) ([fb288b9](https://github.com/leandroAmariles/shoplab-helpdesk/commit/fb288b9352b5db323dfd15ea8aae176c8360d32f))

## [0.29.0](https://github.com/leandroAmariles/shoplab-helpdesk/compare/v0.28.0...v0.29.0) (2026-11-25)


### Features

* **chat:** [LAB-129] el chat puede consultar a retrieval-service ([#182](https://github.com/leandroAmariles/shoplab-helpdesk/issues/182)) ([674a678](https://github.com/leandroAmariles/shoplab-helpdesk/commit/674a678e038ddda424f59e4bd7a72ae43b99f370))


### Bug Fixes

* **infra:** [LAB-129] correcciones previas a la extracción de retrieval-service ([#180](https://github.com/leandroAmariles/shoplab-helpdesk/issues/180)) ([0db167b](https://github.com/leandroAmariles/shoplab-helpdesk/commit/0db167b576d385a98f5b07a218af6f61707a8b48))

## [0.28.0](https://github.com/leandroAmariles/shoplab-helpdesk/compare/v0.27.0...v0.28.0) (2026-11-25)


### Features

* **gateway:** [LAB-107] gateway estrangulador en entorno local y documentación ([#178](https://github.com/leandroAmariles/shoplab-helpdesk/issues/178)) ([75f9310](https://github.com/leandroAmariles/shoplab-helpdesk/commit/75f9310e58743c5edaaa09594343bb8a3b606e7a))
* **infra:** [LAB-110] local multi-repo development environment with compose and clone-all ([#176](https://github.com/leandroAmariles/shoplab-helpdesk/issues/176)) ([f0a41fd](https://github.com/leandroAmariles/shoplab-helpdesk/commit/f0a41fd0291b69fb96b6299da48e322995bc5b89))

## [0.27.0](https://github.com/leandroAmariles/shoplab-helpdesk/compare/v0.26.0...v0.27.0) (2026-11-24)


### Features

* **architecture:** [LAB-109] separar ingest, eval y frontend en repos propios ([#174](https://github.com/leandroAmariles/shoplab-helpdesk/issues/174)) ([cfdb996](https://github.com/leandroAmariles/shoplab-helpdesk/commit/cfdb99626bd7d4399ede8f9247808675c9c36b56))
* **ci:** [LAB-103] workflows reutilizables y plantilla de servicio ([#173](https://github.com/leandroAmariles/shoplab-helpdesk/issues/173)) ([d53179f](https://github.com/leandroAmariles/shoplab-helpdesk/commit/d53179f1f519e5d32e67ddd60cfed34e91fad970))
* **contracts:** [LAB-106] HTTP OpenAPI contracts, Angular client, and Spring Cloud Contract tests ([#171](https://github.com/leandroAmariles/shoplab-helpdesk/issues/171)) ([a5a6150](https://github.com/leandroAmariles/shoplab-helpdesk/commit/a5a6150d8bf19e441058ccfebd8b46062fe1829a))

## [0.26.0](https://github.com/leandroAmariles/shoplab-helpdesk/compare/v0.25.0...v0.26.0) (2026-11-23)


### Features

* **docs:** [LAB-128] add early extraction service map and update related ADRs ([#169](https://github.com/leandroAmariles/shoplab-helpdesk/issues/169)) ([8fa4716](https://github.com/leandroAmariles/shoplab-helpdesk/commit/8fa471621d509afa3e52343715d591167306ff35))

## [0.25.0](https://github.com/leandroAmariles/shoplab-helpdesk/compare/v0.24.0...v0.25.0) (2026-11-23)


### Features

* **contracts:** [LAB-108] paquetes versionados para shoplab-contracts ([#167](https://github.com/leandroAmariles/shoplab-helpdesk/issues/167)) ([dae4b9a](https://github.com/leandroAmariles/shoplab-helpdesk/commit/dae4b9af1be839f79014e622e050d5f484438b79))

## [0.24.0](https://github.com/leandroAmariles/shoplab-helpdesk/compare/v0.23.0...v0.24.0) (2026-11-23)


### Features

* **ml:** [LAB-118] clasificador de intención con scikit-learn ([#165](https://github.com/leandroAmariles/shoplab-helpdesk/issues/165)) ([119717d](https://github.com/leandroAmariles/shoplab-helpdesk/commit/119717dbdf4356103b30624c886e56c06c8bfba1))

## [0.23.0](https://github.com/leandroAmariles/shoplab-helpdesk/compare/v0.22.0...v0.23.0) (2026-11-23)


### Features

* **chat:** [LAB-33] feedback de respuestas y promoción a casos golden ([#164](https://github.com/leandroAmariles/shoplab-helpdesk/issues/164)) ([8b1f8fe](https://github.com/leandroAmariles/shoplab-helpdesk/commit/8b1f8fecab2861e41db69fb371c1a9f690bca15b))
* **eval:** [LAB-32] pantalla de administración de evaluación con historial y métricas ([#162](https://github.com/leandroAmariles/shoplab-helpdesk/issues/162)) ([fca581f](https://github.com/leandroAmariles/shoplab-helpdesk/commit/fca581f6b718fb826b5467d03efe87bd224e482e))

## [0.22.0](https://github.com/leandroAmariles/shoplab-helpdesk/compare/v0.21.0...v0.22.0) (2026-11-21)


### Features

* **eval:** [LAB-31] persistencia de las ejecuciones de evaluación ([#151](https://github.com/leandroAmariles/shoplab-helpdesk/issues/151)) ([99ab321](https://github.com/leandroAmariles/shoplab-helpdesk/commit/99ab321171bc664c7a55281a83af9e75fe1343e1))
* **ml:** [LAB-117] dataset etiquetado de intenciones del cliente ([#161](https://github.com/leandroAmariles/shoplab-helpdesk/issues/161)) ([a677947](https://github.com/leandroAmariles/shoplab-helpdesk/commit/a6779470cc68328b7b4c8b8b460ff25a876896e9))

## [0.21.0](https://github.com/leandroAmariles/shoplab-helpdesk/compare/v0.20.0...v0.21.0) (2026-11-20)


### Features

* **ml:** [LAB-116] análisis exploratorio de Olist con Pandas y NumPy ([#149](https://github.com/leandroAmariles/shoplab-helpdesk/issues/149)) ([da340f9](https://github.com/leandroAmariles/shoplab-helpdesk/commit/da340f9cbcac6431981783d27d07a8de5ee07711))

## [0.20.0](https://github.com/leandroAmariles/shoplab-helpdesk/compare/v0.19.2...v0.20.0) (2026-11-20)


### Features

* **chat:** [LAB-85] prompts versionados en Langfuse ([#147](https://github.com/leandroAmariles/shoplab-helpdesk/issues/147)) ([be7c05b](https://github.com/leandroAmariles/shoplab-helpdesk/commit/be7c05b70810a00bb2a24a4a623c14429164c06f))

## [0.19.2](https://github.com/leandroAmariles/shoplab-helpdesk/compare/v0.19.1...v0.19.2) (2026-11-19)


### Bug Fixes

* **chat:** [LAB-114] quita del stream el delimitador que el modelo repite ([#145](https://github.com/leandroAmariles/shoplab-helpdesk/issues/145)) ([7f8b1a8](https://github.com/leandroAmariles/shoplab-helpdesk/commit/7f8b1a8e53892688c581c5b313f021987ad09279))

## [0.19.1](https://github.com/leandroAmariles/shoplab-helpdesk/compare/v0.19.0...v0.19.1) (2026-11-19)


### Bug Fixes

* **images:** [LAB-78] actualiza nginx del frontend y consolida las dependencias abiertas ([#143](https://github.com/leandroAmariles/shoplab-helpdesk/issues/143)) ([3785ce1](https://github.com/leandroAmariles/shoplab-helpdesk/commit/3785ce152e64d13d0ab22b83dec47a98dfc435f7))

## [0.19.0](https://github.com/leandroAmariles/shoplab-helpdesk/compare/v0.18.0...v0.19.0) (2026-11-19)


### Features

* **chat:** [LAB-114] conversación natural acotada (saludos y cortesías) ([#131](https://github.com/leandroAmariles/shoplab-helpdesk/issues/131)) ([5fae385](https://github.com/leandroAmariles/shoplab-helpdesk/commit/5fae385de183083667a7e63f5a30e280e424e973))
* **eval:** [LAB-28] métricas de recuperación (hit rate, MRR, recall) ([#129](https://github.com/leandroAmariles/shoplab-helpdesk/issues/129)) ([a3d556c](https://github.com/leandroAmariles/shoplab-helpdesk/commit/a3d556cd07938cdd0290aca0df2d0887d7daad32))
* **eval:** [LAB-29] métricas de calidad de respuesta (fidelidad, relevancia, precisión del contexto) ([#132](https://github.com/leandroAmariles/shoplab-helpdesk/issues/132)) ([6ba06d7](https://github.com/leandroAmariles/shoplab-helpdesk/commit/6ba06d72eea9db0479f6ceb2a445d8ffca371c4d))

## [0.18.0](https://github.com/leandroAmariles/shoplab-helpdesk/compare/v0.17.0...v0.18.0) (2026-11-18)


### Features

* **chat:** [LAB-84] gateway de modelos con LiteLLM ([#126](https://github.com/leandroAmariles/shoplab-helpdesk/issues/126)) ([5fd7cc1](https://github.com/leandroAmariles/shoplab-helpdesk/commit/5fd7cc1afc6d7fd5069512f43262497f16ff223a))
* **eval:** [LAB-27] dataset golden de preguntas y respuestas ([#128](https://github.com/leandroAmariles/shoplab-helpdesk/issues/128)) ([3bb4690](https://github.com/leandroAmariles/shoplab-helpdesk/commit/3bb4690be24ae0d828ac1f4c2fb72455dd4a596d))

## [0.17.0](https://github.com/leandroAmariles/shoplab-helpdesk/compare/v0.16.0...v0.17.0) (2026-11-12)


### Features

* **chat:** [LAB-64] trazas de LLM con Langfuse autoalojado ([#114](https://github.com/leandroAmariles/shoplab-helpdesk/issues/114)) ([2c92ef4](https://github.com/leandroAmariles/shoplab-helpdesk/commit/2c92ef49ad23510af6e8fdc297b4c88a803df74a))

## [0.16.0](https://github.com/leandroAmariles/shoplab-helpdesk/compare/v0.15.0...v0.16.0) (2026-11-10)


### Features

* **notebooks:** [LAB-26] notebook comparativo de estrategias de chunking ([#112](https://github.com/leandroAmariles/shoplab-helpdesk/issues/112)) ([9b78ecb](https://github.com/leandroAmariles/shoplab-helpdesk/commit/9b78ecb3737758507b9062a4f5533d4662126266))

## [0.15.0](https://github.com/leandroAmariles/shoplab-helpdesk/compare/v0.14.0...v0.15.0) (2026-11-10)


### Features

* **retrieval:** [LAB-25] pantalla de administración de documentos ([#110](https://github.com/leandroAmariles/shoplab-helpdesk/issues/110)) ([27a9dd7](https://github.com/leandroAmariles/shoplab-helpdesk/commit/27a9dd702d016889b1ecf77f2765ac66573825e0))

## [0.14.0](https://github.com/leandroAmariles/shoplab-helpdesk/compare/v0.13.0...v0.14.0) (2026-11-07)


### Features

* **chat:** [LAB-24] memoria de la conversación ([#107](https://github.com/leandroAmariles/shoplab-helpdesk/issues/107)) ([24a3cd3](https://github.com/leandroAmariles/shoplab-helpdesk/commit/24a3cd3862702d0545382b266a757a59ac103bbf))

## [0.13.0](https://github.com/leandroAmariles/shoplab-helpdesk/compare/v0.12.0...v0.13.0) (2026-11-04)


### Features

* **chat:** [LAB-23] citas a la fuente en cada respuesta ([#96](https://github.com/leandroAmariles/shoplab-helpdesk/issues/96)) ([bfde385](https://github.com/leandroAmariles/shoplab-helpdesk/commit/bfde385fa47f9dd0862cad57884299ce31270683))

## [0.12.0](https://github.com/leandroAmariles/shoplab-helpdesk/compare/v0.11.0...v0.12.0) (2026-11-01)


### Features

* **chat:** [LAB-22] respuestas aumentadas con los documentos (RAG) ([#94](https://github.com/leandroAmariles/shoplab-helpdesk/issues/94)) ([851a66f](https://github.com/leandroAmariles/shoplab-helpdesk/commit/851a66fdbc93c29c309c184695726c8384abe5b0))

## [0.11.0](https://github.com/leandroAmariles/shoplab-helpdesk/compare/v0.10.0...v0.11.0) (2026-11-01)


### Features

* **retrieval:** [LAB-21] embeddings calculados solo en retrieval ([#92](https://github.com/leandroAmariles/shoplab-helpdesk/issues/92)) ([ea9ea67](https://github.com/leandroAmariles/shoplab-helpdesk/commit/ea9ea67d6d162099692e380bff8a6dd708dbaf66))

## [0.10.0](https://github.com/leandroAmariles/shoplab-helpdesk/compare/v0.9.0...v0.10.0) (2026-10-31)


### Features

* **ingest:** [LAB-20] parseo y chunking de documentos ([#80](https://github.com/leandroAmariles/shoplab-helpdesk/issues/80)) ([3304478](https://github.com/leandroAmariles/shoplab-helpdesk/commit/33044781ff07dda932432f982319f88bbec19c5c))

## [0.9.0](https://github.com/leandroAmariles/shoplab-helpdesk/compare/v0.8.0...v0.9.0) (2026-10-27)


### Features

* **retrieval:** [LAB-19] esquema retrieval con documentos y chunks vectorizados ([#78](https://github.com/leandroAmariles/shoplab-helpdesk/issues/78)) ([3368764](https://github.com/leandroAmariles/shoplab-helpdesk/commit/3368764d5f3bfde49ec45b5b7c64262830c7341e))

## [0.8.0](https://github.com/leandroAmariles/shoplab-helpdesk/compare/v0.7.0...v0.8.0) (2026-10-27)


### Features

* **kb:** [LAB-18] corpus de políticas y FAQs de la tienda ([#76](https://github.com/leandroAmariles/shoplab-helpdesk/issues/76)) ([ed9fa34](https://github.com/leandroAmariles/shoplab-helpdesk/commit/ed9fa34200a6f4ff5d107025216638f1274e7e6f))

## [0.7.0](https://github.com/leandroAmariles/shoplab-helpdesk/compare/v0.6.0...v0.7.0) (2026-10-27)


### Features

* **data:** [LAB-17] carga del dataset Olist en esquemas por contexto ([#74](https://github.com/leandroAmariles/shoplab-helpdesk/issues/74)) ([514347a](https://github.com/leandroAmariles/shoplab-helpdesk/commit/514347af6fc9383d028280025743e600f089821f))

## [0.6.0](https://github.com/leandroAmariles/shoplab-helpdesk/compare/v0.5.0...v0.6.0) (2026-10-27)


### Features

* **chat:** [LAB-14] pantalla de chat con streaming y Markdown ([#70](https://github.com/leandroAmariles/shoplab-helpdesk/issues/70)) ([12db754](https://github.com/leandroAmariles/shoplab-helpdesk/commit/12db75421f47aa55f83b6ee1959843f074746d65))

## [0.5.0](https://github.com/leandroAmariles/shoplab-helpdesk/compare/v0.4.0...v0.5.0) (2026-10-27)


### Features

* **frontend:** [LAB-13] app Angular base con layout, proxy y Material ([#68](https://github.com/leandroAmariles/shoplab-helpdesk/issues/68)) ([73f48cd](https://github.com/leandroAmariles/shoplab-helpdesk/commit/73f48cd6f699c65a1b66b81db10844bcdcaff255))

## [0.4.0](https://github.com/leandroAmariles/shoplab-helpdesk/compare/v0.3.0...v0.4.0) (2026-10-26)


### Features

* **chat:** [LAB-12] respuesta del chat en streaming (SSE) ([#64](https://github.com/leandroAmariles/shoplab-helpdesk/issues/64)) ([f5644f9](https://github.com/leandroAmariles/shoplab-helpdesk/commit/f5644f98bb2448cb10bd79d19ca06f612f3cd446))

## [0.3.0](https://github.com/leandroAmariles/shoplab-helpdesk/compare/v0.2.0...v0.3.0) (2026-10-26)


### Features

* **observability:** [LAB-102] métricas base con Prometheus y Grafana ([#61](https://github.com/leandroAmariles/shoplab-helpdesk/issues/61)) ([77aebd1](https://github.com/leandroAmariles/shoplab-helpdesk/commit/77aebd130a26691d3b008efdd880be6d02f0bac2))

## [0.2.0](https://github.com/leandroAmariles/shoplab-helpdesk/compare/v0.1.1...v0.2.0) (2026-10-26)


### Features

* **ci:** [LAB-81] despliegue continuo a dev con kustomize edit set image ([#55](https://github.com/leandroAmariles/shoplab-helpdesk/issues/55)) ([b84595c](https://github.com/leandroAmariles/shoplab-helpdesk/commit/b84595c216b9f1754ce927080bd064810ce80d8c))


### Bug Fixes

* **ci:** [LAB-81] acepta el formato canónico de kustomize en el overlay dev ([#57](https://github.com/leandroAmariles/shoplab-helpdesk/issues/57)) ([931489c](https://github.com/leandroAmariles/shoplab-helpdesk/commit/931489c7643a3e1142a7e459320262036323756a))
* **ci:** [LAB-81] ejecuta policy-check de infra con bash ([#58](https://github.com/leandroAmariles/shoplab-helpdesk/issues/58)) ([5b99cff](https://github.com/leandroAmariles/shoplab-helpdesk/commit/5b99cfff8e892d7ab005e9c033f46a2dc5aad57d))

## [0.1.1](https://github.com/leandroAmariles/shoplab-helpdesk/compare/v0.1.0...v0.1.1) (2026-10-24)


### Bug Fixes

* **ci:** [LAB-77] exime a Dependabot por autor del PR y no por actor ([#32](https://github.com/leandroAmariles/shoplab-helpdesk/issues/32)) ([8a62c6f](https://github.com/leandroAmariles/shoplab-helpdesk/commit/8a62c6f8676e198b7816c9e4e2e3460337510b06))

## 0.1.0 (2026-10-24)


### Features

* [LAB-9] monorepo estructura ([abf1122](https://github.com/leandroAmariles/shoplab-helpdesk/commit/abf112295a1537844c3f47e9b4461c0f15bfd453))
