# Third-Party Notices and Licenses

AgentLoupe is an open-source project licensed under the [MIT License](LICENSE).

This document contains an exhaustive inventory of third-party open-source software libraries used by AgentLoupe across its Python core package, browser UI, VS Code extension, product landing page, and OpenTelemetry Collector components, along with their declared SPDX licenses, authors/attributions, and reference links.

## License Compliance Policy

AgentLoupe enforces a strict **zero-copyleft policy** for all distributed artifacts. Every dependency included in AgentLoupe distributions is licensed under permissive terms (such as MIT, Apache-2.0, BSD-2-Clause, BSD-3-Clause, ISC, PSF-2.0, Unlicense, or weak file-level copyleft such as MPL-2.0 for standalone libraries). No GPL, AGPL, SSPL, or viral copyleft licenses are utilized in production distributions.

## Table of Contents

1. [Python Ecosystem Dependencies (`pyproject.toml`)](#1-python-ecosystem-dependencies)
2. [Browser UI Dependencies (`ui/package.json`)](#2-browser-ui-dependencies)
3. [VS Code Extension Dependencies (`editors/vscode/package.json`)](#3-vs-code-extension-dependencies)
4. [Product Landing Page Dependencies (`landing-page/package.json`)](#4-product-landing-page-dependencies)
5. [OpenTelemetry Collector Go Components (`collector/go.mod`)](#5-opentelemetry-collector-go-components)
6. [SPDX License References](#6-spdx-license-references)

---

## 1. Python Ecosystem Dependencies

The following 152 libraries are utilized within the Python runtime and development environments:

| Package | Version | SPDX License | Author / Maintainer | Project Link |
| :--- | :--- | :--- | :--- | :--- |
| `aiofile` | `3.12.3` | `Apache-2.0` | Dmitry Orlov <me@mosquito.su> | [aiofile](https://github.com/mosquito/aiofile) |
| `annotated-doc` | `0.0.5` | `MIT` | =?utf-8?q?Sebasti=C3=A1n_Ram=C3=ADrez?= <tiangolo@gmail.com> | [annotated-doc](https://github.com/fastapi/annotated-doc) |
| `annotated-types` | `0.8.0` | `MIT` | Adrian Garcia Badaracco <1755071+adriangb@users.noreply.github.com>, Samuel Colvin <s@muelcolvin.com>, Zac Hatfield-Dodds <zac@zhd.dev> | [annotated-types](https://github.com/annotated-types/annotated-types) |
| `anthropic` | `2.3.0` | `Apache-2.0` | Anthropic <support@anthropic.com> | [anthropic](https://github.com/anthropics/anthropic-sdk-python) |
| `anyio` | `4.15.1` | `MIT` | Alex Grönholm <alex.gronholm@nextday.fi> | [anyio](https://anyio.readthedocs.io/en/stable/versionhistory.html) |
| `argcomplete` | `3.7.2` | `Apache-2.0` | Andrey Kislyuk | [argcomplete](https://github.com/kislyuk/argcomplete) |
| `attrs` | `26.1.0` | `MIT` | Hynek Schlawack <hs@ox.cx> | [attrs](https://www.attrs.org/en/stable/changelog.html) |
| `Authlib` | `1.9.1` | `BSD-3-Clause` | Hsiaoming Yang <me@lepture.com> | [Authlib](https://github.com/authlib/authlib) |
| `babel` | `2.18.0` | `BSD-3-Clause` | Armin Ronacher | [babel](https://babel.pocoo.org/) |
| `backrefs` | `8.3` | `MIT` | Isaac Muse <Isaac.Muse@gmail.com> | [backrefs](https://github.com/facelessuser/backrefs) |
| `beartype` | `0.23.1` | `MIT` | Cecil Curry <leycec@gmail.com> | [beartype](UNKNOWN) |
| `boolean.py` | `5.0` | `BSD-2-Clause` | Sebastian Kraemer | [boolean.py](https://github.com/bastikr/boolean.py) |
| `CacheControl` | `0.14.4` | `Apache-2.0` | Eric Larson, Frost Ming, William Woodruff | [CacheControl](https://pypi.org/project/CacheControl/) |
| `cachetools` | `7.2.8` | `MIT` | Thomas Kemmer <tkemmer@computer.org> | [cachetools](https://github.com/tkem/cachetools/) |
| `caio` | `0.12.10` | `Apache-2.0` | Dmitry Orlov <me@mosquito.su> | [caio](UNKNOWN) |
| `certifi` | `2026.10.23` | `MPL-2.0` | Kenneth Reitz | [certifi](https://github.com/certifi/python-certifi) |
| `cffi` | `2.1.1` | `MIT-0` | Armin Rigo, Maciej Fijalkowski | [cffi](https://cffi.readthedocs.io/en/latest/whatsnew.html) |
| `charset-normalizer` | `3.5.2` | `MIT` | "Ahmed R. TAHRI" <tahri.ahmed@proton.me> | [charset-normalizer](https://github.com/jawah/charset_normalizer/blob/master/CHANGELOG.md) |
| `click` | `8.5.0` | `BSD-3-Clause` | UNKNOWN | [click](https://github.com/pallets/click/) |
| `colorama` | `0.4.6` | `BSD-3-Clause` | Jonathan Hartley <tartley@tartley.com> | [colorama](https://github.com/tartley/colorama) |
| `cryptography` | `50.0.2` | `Apache-2.0 OR BSD-3-Clause` | The Python Cryptographic Authority and individual contributors <cryptography-dev@python.org> | [cryptography](https://github.com/pyca/cryptography) |
| `cyclonedx-python-lib` | `11.12.0` | `Apache-2.0` | Paul Horton | [cyclonedx-python-lib](https://github.com/CycloneDX/cyclonedx-python-lib/#readme) |
| `defusedxml` | `0.7.1` | `PSF-2.0` | Christian Heimes | [defusedxml](https://github.com/tiran/defusedxml) |
| `distro` | `1.9.0` | `Apache-2.0` | Nir Cohen | [distro](https://github.com/python-distro/distro) |
| `dnspython` | `2.9.1` | `ISC` | Bob Halley | [dnspython](https://www.dnspython.org) |
| `docstring_parser` | `0.18.0` | `MIT` | Marcin Kurczewski <dash@wind.garden> | [docstring_parser](https://github.com/rr-/docstring_parser) |
| `email-validator` | `2.3.0` | `Unlicense` | Joshua Tauberer | [email-validator](https://github.com/JoshData/python-email-validator) |
| `exceptiongroup` | `1.3.1` | `MIT` | Alex Grönholm <alex.gronholm@nextday.fi> | [exceptiongroup](https://github.com/agronholm/exceptiongroup/blob/main/CHANGES.rst) |
| `executing` | `2.3.0` | `MIT` | Alex Hall <alex.mojaki@gmail.com> | [executing](https://github.com/alexmojaki/executing) |
| `fastapi` | `0.162.0` | `MIT` | Sebastián Ramírez <tiangolo@gmail.com> | [fastapi](https://github.com/fastapi/fastapi) |
| `fastmcp-slim` | `4.1.4` | `Apache-2.0` | Jeremiah Lowin, Nate Nowack | [fastmcp-slim](https://gofastmcp.com) |
| `filelock` | `4.2.10` | `MIT` | UNKNOWN | [filelock](https://github.com/tox-dev/filelock) |
| `genai-prices` | `0.2.1` | `MIT` | Samuel Colvin <samuel@pydantic.dev> | [genai-prices](https://github.com/pydantic/genai-prices) |
| `ghp-import` | `2.1.0` | `Apache-2.0` | Paul Joseph Davis | [ghp-import](https://github.com/c-w/ghp-import) |
| `google-auth` | `2.62.0` | `Apache-2.0` | Google Cloud Platform | [google-auth](https://github.com/googleapis/google-cloud-python/tree/main/packages/google-auth) |
| `google-genai` | `2.34.0` | `Apache-2.0` | Google LLC <googleapis-packages@google.com> | [google-genai](https://github.com/googleapis/python-genai) |
| `googleapis-common-protos` | `1.76.0` | `Apache-2.0` | Google LLC <googleapis-packages@google.com> | [googleapis-common-protos](https://github.com/googleapis/google-cloud-python/tree/main/packages/googleapis-common-protos) |
| `griffelib` | `2.4.1` | `ISC` | Timothée Mazzucotelli <dev@pawamoy.fr> | [griffelib](https://mkdocstrings.github.io/griffe) |
| `h11` | `0.16.0` | `MIT` | Nathaniel J. Smith | [h11](https://github.com/python-hyper/h11) |
| `httpcore` | `1.0.9` | `BSD-3-Clause` | Tom Christie <tom@tomchristie.com> | [httpcore](https://www.encode.io/httpcore/) |
| `httpcore2` | `2.16.0` | `BSD-3-Clause` | Tom Christie <tom@tomchristie.com> | [httpcore2](https://github.com/pydantic/httpx2) |
| `httpx` | `0.28.1` | `BSD-3-Clause` | Tom Christie <tom@tomchristie.com> | [httpx](https://github.com/encode/httpx) |
| `httpx2` | `2.16.0` | `BSD-3-Clause` | Tom Christie <tom@tomchristie.com> | [httpx2](https://github.com/pydantic/httpx2) |
| `idna` | `3.20` | `BSD-3-Clause` | Kim Davies <kim+pypi@gumleaf.org> | [idna](https://github.com/kjd/idna) |
| `iniconfig` | `2.3.1` | `MIT` | Ronny Pfannschmidt <opensource@ronnypfannschmidt.de>, Holger Krekel <holger.krekel@gmail.com> | [iniconfig](https://github.com/pytest-dev/iniconfig) |
| `Jinja2` | `3.1.6` | `BSD-3-Clause` | UNKNOWN | [Jinja2](https://github.com/pallets/jinja/) |
| `jiter` | `0.18.0` | `MIT` | Samuel Colvin <s@muelcolvin.com> | [jiter](https://github.com/pydantic/jiter/) |
| `joserfc` | `1.7.7` | `BSD-3-Clause` | Hsiaoming Yang <me@lepture.com> | [joserfc](https://github.com/authlib/joserfc) |
| `jsonpatch` | `1.38` | `BSD-3-Clause` | Stefan Kögl | [jsonpatch](https://github.com/stefankoegl/python-json-patch) |
| `jsonpointer` | `3.6` | `BSD-3-Clause` | Stefan Kögl | [jsonpointer](https://github.com/stefankoegl/python-json-pointer) |
| `jsonschema` | `4.26.0` | `MIT` | Julian Berman <Julian+jsonschema@GrayVines.com> | [jsonschema](https://github.com/python-jsonschema/jsonschema) |
| `jsonschema-specifications` | `2025.9.1` | `MIT` | Julian Berman <Julian+jsonschema-specifications@GrayVines.com> | [jsonschema-specifications](https://github.com/python-jsonschema/jsonschema-specifications) |
| `langchain-core` | `1.7.3` | `MIT` | UNKNOWN | [langchain-core](https://docs.langchain.com/) |
| `langchain-protocol` | `0.0.20` | `MIT` | UNKNOWN | [langchain-protocol](https://github.com/langchain-ai/agent-protocol/tree/main/streaming) |
| `langgraph` | `1.2.19` | `MIT` | UNKNOWN | [langgraph](https://docs.langchain.com/oss/python/langgraph/overview) |
| `langgraph-checkpoint` | `4.3.1` | `MIT` | UNKNOWN | [langgraph-checkpoint](https://github.com/langchain-ai/langgraph/tree/main/libs/checkpoint) |
| `langgraph-prebuilt` | `1.1.1` | `MIT` | UNKNOWN | [langgraph-prebuilt](https://github.com/langchain-ai/langgraph/tree/main/libs/prebuilt) |
| `langgraph-sdk` | `0.4.11` | `MIT` | UNKNOWN | [langgraph-sdk](https://github.com/langchain-ai/langgraph/tree/main/libs/sdk-py) |
| `langsmith` | `0.14.16` | `MIT` | LangChain | [langsmith](https://github.com/langchain-ai/langsmith-python) |
| `license-expression` | `30.4.4` | `Apache-2.0` | nexB. Inc. and others | [license-expression](https://github.com/aboutcode-org/license-expression) |
| `logfire` | `5.4.0` | `MIT` | Pydantic Team <engineering@pydantic.dev>, Samuel Colvin <samuel@pydantic.dev>, Hasan Ramezani <hasan@pydantic.dev>, Adrian Garcia Badaracco <adrian@pydantic.dev>, David Montague <david@pydantic.dev>, Marcelo Trylesinski <marcelo@pydantic.dev>, David Hewitt <david.hewitt@pydantic.dev>, Alex Hall <alex@pydantic.dev>, Jiri Kuncar <jiri@pydantic.dev> | [logfire](https://pydantic.dev/logfire) |
| `logfire-api` | `5.4.0` | `MIT` | Pydantic Team <engineering@pydantic.dev>, Samuel Colvin <samuel@pydantic.dev>, Hasan Ramezani <hasan@pydantic.dev>, Adrian Garcia Badaracco <adrian@pydantic.dev>, David Montague <david@pydantic.dev>, Marcelo Trylesinski <marcelo@pydantic.dev>, David Hewitt <david.hewitt@pydantic.dev>, Alex Hall <alex@pydantic.dev> | [logfire-api](UNKNOWN) |
| `logfire-sdk` | `5.4.0` | `MIT` | Pydantic Team <engineering@pydantic.dev>, Samuel Colvin <samuel@pydantic.dev>, Hasan Ramezani <hasan@pydantic.dev>, Adrian Garcia Badaracco <adrian@pydantic.dev>, David Montague <david@pydantic.dev>, Marcelo Trylesinski <marcelo@pydantic.dev>, David Hewitt <david.hewitt@pydantic.dev>, Alex Hall <alex@pydantic.dev>, Jiri Kuncar <jiri@pydantic.dev> | [logfire-sdk](https://pydantic.dev/logfire) |
| `Markdown` | `3.11.3` | `BSD-3-Clause` | Manfred Stienstra, Yuri Takhteyev | [Markdown](https://Python-Markdown.github.io/) |
| `markdown-it-py` | `4.2.0` | `MIT` | Chris Sewell <chrisj_sewell@hotmail.com> | [markdown-it-py](https://github.com/executablebooks/markdown-it-py) |
| `MarkupSafe` | `3.0.4` | `BSD-3-Clause` | UNKNOWN | [MarkupSafe](https://github.com/pallets/markupsafe/) |
| `mcp` | `2.3.0` | `MIT` | Model Context Protocol a Series of LF Projects, LLC. | [mcp](https://modelcontextprotocol.io) |
| `mcp-types` | `2.3.0` | `MIT` | Model Context Protocol a Series of LF Projects, LLC. | [mcp-types](https://modelcontextprotocol.io) |
| `mdurl` | `0.1.2` | `MIT` | Taneli Hukkinen <hukkin@users.noreply.github.com> | [mdurl](https://github.com/executablebooks/mdurl) |
| `mergedeep` | `1.3.4` | `MIT` | Travis Clarke | [mergedeep](https://github.com/clarketm/mergedeep) |
| `mkdocs` | `1.6.1` | `BSD-2-Clause` | Tom Christie <tom@tomchristie.com> | [mkdocs](https://github.com/mkdocs/mkdocs) |
| `mkdocs-get-deps` | `0.2.2` | `MIT` | Oleh Prypin <oleh@pryp.in> | [mkdocs-get-deps](https://github.com/mkdocs/get-deps) |
| `mkdocs-material` | `9.8.1` | `MIT` | Martin Donath <martin.donath@squidfunk.com> | [mkdocs-material](https://github.com/squidfunk/mkdocs-material) |
| `mkdocs-material-extensions` | `1.3.1` | `MIT` | Isaac Muse <Isaac.Muse@gmail.com> | [mkdocs-material-extensions](https://github.com/facelessuser/mkdocs-material-extensions) |
| `msgpack` | `1.2.4` | `Apache-2.0` | Inada Naoki <songofacandy@gmail.com> | [msgpack](https://msgpack.org/) |
| `openai` | `3.42.0` | `Apache-2.0` | OpenAI <support@openai.com> | [openai](https://github.com/openai/openai-python) |
| `opentelemetry-api` | `1.45.2` | `Apache-2.0` | OpenTelemetry Authors <cncf-opentelemetry-contributors@lists.cncf.io> | [opentelemetry-api](https://github.com/open-telemetry/opentelemetry-python/tree/main/opentelemetry-api) |
| `opentelemetry-exporter-http-transport` | `0.66b2` | `Apache-2.0` | OpenTelemetry Authors <cncf-opentelemetry-contributors@lists.cncf.io> | [opentelemetry-exporter-http-transport](https://github.com/open-telemetry/opentelemetry-python/tree/main/exporter/opentelemetry-exporter-http-transport) |
| `opentelemetry-exporter-otlp-common` | `0.66b2` | `Apache-2.0` | OpenTelemetry Authors <cncf-opentelemetry-contributors@lists.cncf.io> | [opentelemetry-exporter-otlp-common](https://github.com/open-telemetry/opentelemetry-python/tree/main/exporter/opentelemetry-exporter-otlp-common) |
| `opentelemetry-exporter-otlp-proto-common` | `1.45.2` | `Apache-2.0` | OpenTelemetry Authors <cncf-opentelemetry-contributors@lists.cncf.io> | [opentelemetry-exporter-otlp-proto-common](https://github.com/open-telemetry/opentelemetry-python/tree/main/exporter/opentelemetry-exporter-otlp-proto-common) |
| `opentelemetry-exporter-otlp-proto-http` | `1.45.2` | `Apache-2.0` | OpenTelemetry Authors <cncf-opentelemetry-contributors@lists.cncf.io> | [opentelemetry-exporter-otlp-proto-http](https://github.com/open-telemetry/opentelemetry-python/tree/main/exporter/opentelemetry-exporter-otlp-proto-http) |
| `opentelemetry-instrumentation` | `0.66b2` | `Apache-2.0` | OpenTelemetry Authors <cncf-opentelemetry-contributors@lists.cncf.io> | [opentelemetry-instrumentation](https://github.com/open-telemetry/opentelemetry-python-contrib/tree/main/opentelemetry-instrumentation) |
| `opentelemetry-instrumentation-httpx` | `0.66b2` | `Apache-2.0` | OpenTelemetry Authors <cncf-opentelemetry-contributors@lists.cncf.io> | [opentelemetry-instrumentation-httpx](https://github.com/open-telemetry/opentelemetry-python-contrib/tree/main/instrumentation/opentelemetry-instrumentation-httpx) |
| `opentelemetry-proto` | `1.45.2` | `Apache-2.0` | OpenTelemetry Authors <cncf-opentelemetry-contributors@lists.cncf.io> | [opentelemetry-proto](https://github.com/open-telemetry/opentelemetry-python/tree/main/opentelemetry-proto) |
| `opentelemetry-sdk` | `1.45.2` | `Apache-2.0` | OpenTelemetry Authors <cncf-opentelemetry-contributors@lists.cncf.io> | [opentelemetry-sdk](https://github.com/open-telemetry/opentelemetry-python/tree/main/opentelemetry-sdk) |
| `opentelemetry-semantic-conventions` | `0.66b2` | `Apache-2.0` | OpenTelemetry Authors <cncf-opentelemetry-contributors@lists.cncf.io> | [opentelemetry-semantic-conventions](https://github.com/open-telemetry/opentelemetry-python/tree/main/opentelemetry-semantic-conventions) |
| `opentelemetry-util-http` | `0.66b2` | `Apache-2.0` | OpenTelemetry Authors <cncf-opentelemetry-contributors@lists.cncf.io> | [opentelemetry-util-http](https://github.com/open-telemetry/opentelemetry-python-contrib/tree/main/util/opentelemetry-util-http) |
| `orjson` | `3.13.0` | `MPL-2.0 AND (Apache-2.0 OR MIT)` | UNKNOWN | [orjson](https://github.com/ijl/orjson) |
| `ormsgpack` | `1.13.0` | `Apache-2.0 OR MIT` | Aviram Hassan <aviramyhassan@gmail.com>, Emanuele Giaquinta <emanuele.giaquinta@gmail.com> | [ormsgpack](https://github.com/ormsgpack/ormsgpack) |
| `packageurl-python` | `0.17.6` | `MIT` | the purl authors | [packageurl-python](https://github.com/package-url/packageurl-python) |
| `packaging` | `26.3` | `Apache-2.0 OR BSD-2-Clause` | Donald Stufft <donald@stufft.io> | [packaging](https://github.com/pypa/packaging) |
| `paginate` | `0.5.7` | `MIT` | Christoph Haas | [paginate](https://github.com/Signum/paginate) |
| `pathspec` | `1.1.1` | `MPL-2.0` | "Caleb P. Burns" <cpburnz@gmail.com> | [pathspec](https://python-path-specification.readthedocs.io/en/latest/index.html) |
| `pip-requirements-parser` | `32.0.1` | `MIT` | The pip authors, nexB. Inc. and others | [pip-requirements-parser](https://github.com/nexB/pip-requirements-parser) |
| `pip_api` | `0.0.35` | `Apache-2.0` | Dustin Ingram <di@python.org> | [pip_api](https://pypi.org/project/pip-api/) |
| `pip_audit` | `2.10.1` | `Apache-2.0` | Alex Cameron | [pip_audit](https://pypi.org/project/pip-audit/) |
| `platformdirs` | `4.14.2` | `MIT` | UNKNOWN | [platformdirs](https://github.com/tox-dev/platformdirs) |
| `pluggy` | `1.7.0` | `MIT` | Holger Krekel | [pluggy](https://github.com/pytest-dev/pluggy) |
| `prompt_toolkit` | `3.0.53` | `BSD-3-Clause` | Jonathan Slenders | [prompt_toolkit](https://github.com/prompt-toolkit/python-prompt-toolkit) |
| `protobuf` | `7.36.2` | `3-Clause BSD License` | protobuf@googlegroups.com | [protobuf](https://developers.google.com/protocol-buffers/) |
| `py-key-value-aio` | `0.4.6` | `Apache-2.0` | UNKNOWN | [py-key-value-aio](UNKNOWN) |
| `py-serializable` | `2.2.0` | `Apache-2.0` | Paul Horton | [py-serializable](https://github.com/madpah/serializable#readme) |
| `pyasn1` | `0.6.5` | `BSD-2-Clause` | Ilya Etingof <etingof@gmail.com> | [pyasn1](https://github.com/pyasn1/pyasn1) |
| `pyasn1_modules` | `0.4.2` | `BSD-3-Clause` | Ilya Etingof | [pyasn1_modules](https://github.com/pyasn1/pyasn1-modules) |
| `pycparser` | `3.12` | `BSD-3-Clause` | Eli Bendersky <eliben@gmail.com> | [pycparser](https://github.com/eliben/pycparser) |
| `pydantic` | `2.14.2` | `MIT` | Samuel Colvin <s@muelcolvin.com>, Eric Jolibois <em.jolibois@gmail.com>, Hasan Ramezani <hasan.r67@gmail.com>, Adrian Garcia Badaracco <1755071+adriangb@users.noreply.github.com>, Terrence Dorsey <terry@pydantic.dev>, David Montague <david@pydantic.dev>, Serge Matveenko <lig@countzero.co>, Marcelo Trylesinski <marcelotryle@gmail.com>, Sydney Runkle <sydneymarierunkle@gmail.com>, David Hewitt <mail@davidhewitt.dev>, Alex Hall <alex.mojaki@gmail.com>, Victorien Plot <contact@vctrn.dev> | [pydantic](https://github.com/pydantic/pydantic) |
| `pydantic-ai` | `2.64.0` | `MIT` | Douwe Maan <douwe@pydantic.dev>, David Sanchez <david.sanchez@pydantic.dev>, Aditya Vardhan <aditya@pydantic.dev>, David Montague <david@pydantic.dev>, Marcelo Trylesinski <marcelotryle@gmail.com>, Alex Hall <alex@pydantic.dev>, Samuel Colvin <samuel@pydantic.dev> | [pydantic-ai](https://pydantic.dev/docs/ai/) |
| `pydantic-ai-slim` | `2.64.0` | `MIT` | Douwe Maan <douwe@pydantic.dev>, David Sanchez <david.sanchez@pydantic.dev>, Aditya Vardhan <aditya@pydantic.dev>, David Montague <david@pydantic.dev>, Marcelo Trylesinski <marcelotryle@gmail.com>, Alex Hall <alex@pydantic.dev>, Samuel Colvin <samuel@pydantic.dev> | [pydantic-ai-slim](https://github.com/pydantic/pydantic-ai/tree/main/pydantic_ai_slim) |
| `pydantic-evals` | `2.64.0` | `MIT` | Samuel Colvin <samuel@pydantic.dev>, Marcelo Trylesinski <marcelotryle@gmail.com>, David Montague <david@pydantic.dev>, Alex Hall <alex@pydantic.dev>, Douwe Maan <douwe@pydantic.dev> | [pydantic-evals](https://pydantic.dev/docs/ai/evals/evals/) |
| `pydantic-graph` | `2.64.0` | `MIT` | Samuel Colvin <samuel@pydantic.dev>, Marcelo Trylesinski <marcelotryle@gmail.com>, David Montague <david@pydantic.dev>, Alex Hall <alex@pydantic.dev>, Douwe Maan <douwe@pydantic.dev> | [pydantic-graph](https://pydantic.dev/docs/ai/graph/graph/) |
| `pydantic-settings` | `2.16.2` | `MIT` | Samuel Colvin <s@muelcolvin.com>, Eric Jolibois <em.jolibois@gmail.com>, Hasan Ramezani <hasan.r67@gmail.com> | [pydantic-settings](https://github.com/pydantic/pydantic-settings) |
| `pydantic_core` | `2.50.2` | `MIT` | Samuel Colvin <s@muelcolvin.com>, Adrian Garcia Badaracco <1755071+adriangb@users.noreply.github.com>, David Montague <david@pydantic.dev>, David Hewitt <mail@davidhewitt.dev>, Sydney Runkle <sydneymarierunkle@gmail.com>, Victorien Plot <contact@vctrn.dev> | [pydantic_core](https://github.com/pydantic) |
| `Pygments` | `2.21.0` | `BSD-2-Clause` | Georg Brandl <georg@python.org> | [Pygments](https://pygments.org) |
| `PyJWT` | `2.15.1` | `MIT` | Jose Padilla <hello@jpadilla.com> | [PyJWT](https://github.com/jpadilla/pyjwt) |
| `pymdown-extensions` | `13.1` | `MIT` | Isaac Muse <Isaac.Muse@gmail.com> | [pymdown-extensions](https://github.com/facelessuser/pymdown-extensions) |
| `pyparsing` | `3.3.3` | `MIT` | Paul McGuire <ptmcg.gm+pyparsing@gmail.com> | [pyparsing](https://github.com/pyparsing/pyparsing/) |
| `pyperclip` | `1.11.0` | `BSD-3-Clause` | Al Sweigart <al@inventwithpython.com> | [pyperclip](https://github.com/asweigart/pyperclip) |
| `pytest` | `9.2.0` | `MIT` | Brianna Laugher, Bruno Oliveira, Floris Bruynooghe, Freya Bruhin, Holger Krekel, Others (See AUTHORS), Ronny Pfannschmidt | [pytest](https://docs.pytest.org/en/latest/) |
| `python-dateutil` | `4.0.0` | `BSD-3-Clause` | Gustavo Niemeyer <gustavo@niemeyer.net> | [python-dateutil](https://github.com/dateutil/dateutil) |
| `python-dotenv` | `1.2.4` | `BSD-3-Clause` | Saurabh Kumar <me+github@saurabh-kumar.com> | [python-dotenv](https://github.com/theskumar/python-dotenv) |
| `python-multipart` | `0.0.33` | `Apache-2.0` | Andrew Dunham <andrew@du.nham.ca> | [python-multipart](https://github.com/Kludex/python-multipart) |
| `pywin32` | `312` | `PSF-2.0` | Mark Hammond (et al) | [pywin32](https://github.com/mhammond/pywin32) |
| `PyYAML` | `6.0.3` | `MIT` | Kirill Simonov | [PyYAML](https://pyyaml.org/) |
| `pyyaml_env_tag` | `1.1` | `MIT` | Waylan Limberg <waylan.limberg@icloud.com> | [pyyaml_env_tag](https://github.com/waylan/pyyaml-env-tag) |
| `referencing` | `0.37.0` | `MIT` | Julian Berman <Julian+referencing@GrayVines.com> | [referencing](https://github.com/python-jsonschema/referencing) |
| `regex` | `2026.9.29` | `Apache-2.0 AND CNRI-Python` | Matthew Barnett <regex@mrabarnett.plus.com> | [regex](https://github.com/mrabarnett/mrab-regex) |
| `requests` | `2.34.2` | `Apache-2.0` | Kenneth Reitz <me@kennethreitz.org> | [requests](https://github.com/psf/requests) |
| `requests-toolbelt` | `1.0.0` | `Apache-2.0` | Ian Cordasco, Cory Benfield | [requests-toolbelt](https://toolbelt.readthedocs.io/) |
| `rich` | `15.0.0` | `MIT` | Will McGugan | [rich](https://github.com/Textualize/rich) |
| `rpds-py` | `2026.9.1` | `MIT` | Julian Berman <Julian+rpds@GrayVines.com> | [rpds-py](https://github.com/crate-py/rpds) |
| `shellingham` | `1.5.4` | `ISC` | Tzu-ping Chung | [shellingham](https://github.com/sarugaku/shellingham) |
| `sniffio` | `1.3.1` | `Apache Software License; MIT License` | "Nathaniel J. Smith" <njs@pobox.com> | [sniffio](https://github.com/python-trio/sniffio) |
| `sortedcontainers` | `2.4.0` | `Apache-2.0` | Grant Jenks | [sortedcontainers](http://www.grantjenks.com/docs/sortedcontainers/) |
| `sse-starlette` | `3.6.0` | `BSD-3-Clause` | sysid <sysid@gmx.de> | [sse-starlette](https://github.com/sysid/sse-starlette) |
| `starlette` | `1.10.0` | `BSD-3-Clause` | Tom Christie <tom@tomchristie.com> | [starlette](https://github.com/Kludex/starlette) |
| `tenacity` | `9.1.4` | `Apache-2.0` | Julien Danjou | [tenacity](https://github.com/jd/tenacity) |
| `tiktoken` | `0.14.0` | `MIT` | Shantanu Jain | [tiktoken](https://github.com/openai/tiktoken) |
| `tomli` | `2.5.0` | `MIT` | Taneli Hukkinen <hukkin@users.noreply.github.com> | [tomli](https://github.com/hukkin/tomli) |
| `tomli_w` | `1.2.0` | `MIT` | Taneli Hukkinen <hukkin@users.noreply.github.com> | [tomli_w](https://github.com/hukkin/tomli-w) |
| `truststore` | `0.10.5` | `MIT` | Seth Michael Larson <sethmichaellarson@gmail.com>, David Glick <david@glicksoftware.com> | [truststore](https://github.com/sethmlarson/truststore) |
| `typer` | `0.28.0` | `MIT` | Sebastián Ramírez <tiangolo@gmail.com> | [typer](https://github.com/fastapi/typer) |
| `typing-inspection` | `0.4.4` | `MIT` | Victorien Plot <contact@vctrn.dev> | [typing-inspection](https://github.com/pydantic/typing-inspection) |
| `typing_extensions` | `4.16.0` | `PSF-2.0` | "Guido van Rossum, Jukka Lehtosalo, Łukasz Langa, Michael Lee" <levkivskyi@gmail.com> | [typing_extensions](https://github.com/python/typing_extensions) |
| `tzdata` | `2026.6` | `Apache-2.0` | Python Software Foundation | [tzdata](https://github.com/python/tzdata) |
| `urllib3` | `2.8.0` | `MIT` | Andrey Petrov <andrey.petrov@shazow.net> | [urllib3](https://github.com/urllib3/urllib3/blob/main/CHANGES.rst) |
| `uuid_utils` | `0.19.0` | `BSD-3-Clause` | Amin Alaee <mohammadamin.alaee@gmail.com> | [uuid_utils](https://github.com/aminalaee/uuid-utils) |
| `uvicorn` | `0.54.0` | `BSD-3-Clause` | Tom Christie <tom@tomchristie.com> | [uvicorn](https://uvicorn.dev/) |
| `watchdog` | `7.1.0` | `Apache-2.0` | Mickaël Schoentgen | [watchdog](https://github.com/gorakhargosh/watchdog) |
| `websockets` | `17.4` | `BSD-3-Clause` | Aymeric Augustin <aymeric.augustin@m4x.org> | [websockets](https://github.com/python-websockets/websockets) |
| `wrapt` | `2.5.2` | `BSD-2-Clause` | Graham Dumpleton <Graham.Dumpleton@gmail.com> | [wrapt](https://github.com/GrahamDumpleton/wrapt) |
| `xxhash` | `4.0.2` | `BSD-2-Clause` | Yue Du | [xxhash](https://github.com/ifduyue/python-xxhash) |
| `zstandard` | `0.25.0` | `BSD-3-Clause` | Gregory Szorc <gregory.szorc@gmail.com> | [zstandard](https://github.com/indygreg/python-zstandard) |

---

## 2. Browser UI Dependencies

The following 99 packages are utilized within the AgentLoupe Browser UI (`ui/`):

| Package | Version | SPDX License | Author / Maintainer | Project Link |
| :--- | :--- | :--- | :--- | :--- |
| `@babel/code-frame` | `7.29.7` | `MIT` | The Babel Team | [@babel/code-frame](https://babel.dev/docs/en/next/babel-code-frame) |
| `@babel/compat-data` | `7.29.7` | `MIT` | The Babel Team | [@babel/compat-data](https://github.com/babel/babel#readme) |
| `@babel/core` | `7.29.7` | `MIT` | The Babel Team | [@babel/core](https://babel.dev/docs/en/next/babel-core) |
| `@babel/generator` | `7.29.12` | `MIT` | The Babel Team | [@babel/generator](https://babel.dev/docs/en/next/babel-generator) |
| `@babel/helper-compilation-targets` | `7.29.7` | `MIT` | The Babel Team | [@babel/helper-compilation-targets](https://github.com/babel/babel#readme) |
| `@babel/helper-globals` | `7.29.7` | `MIT` | The Babel Team | [@babel/helper-globals](https://github.com/babel/babel#readme) |
| `@babel/helper-module-imports` | `7.29.7` | `MIT` | The Babel Team | [@babel/helper-module-imports](https://babel.dev/docs/en/next/babel-helper-module-imports) |
| `@babel/helper-module-transforms` | `7.29.7` | `MIT` | The Babel Team | [@babel/helper-module-transforms](https://babel.dev/docs/en/next/babel-helper-module-transforms) |
| `@babel/helper-plugin-utils` | `7.29.7` | `MIT` | The Babel Team | [@babel/helper-plugin-utils](https://babel.dev/docs/en/next/babel-helper-plugin-utils) |
| `@babel/helper-string-parser` | `7.29.11` | `MIT` | The Babel Team | [@babel/helper-string-parser](https://babel.dev/docs/en/next/babel-helper-string-parser) |
| `@babel/helper-validator-identifier` | `7.29.7` | `MIT` | The Babel Team | [@babel/helper-validator-identifier](https://github.com/babel/babel#readme) |
| `@babel/helper-validator-option` | `7.29.7` | `MIT` | The Babel Team | [@babel/helper-validator-option](https://github.com/babel/babel#readme) |
| `@babel/helpers` | `7.29.10` | `MIT` | The Babel Team | [@babel/helpers](https://babel.dev/docs/en/next/babel-helpers) |
| `@babel/parser` | `7.29.12` | `MIT` | The Babel Team | [@babel/parser](https://babel.dev/docs/en/next/babel-parser) |
| `@babel/plugin-transform-react-jsx-self` | `7.29.7` | `MIT` | The Babel Team | [@babel/plugin-transform-react-jsx-self](https://babel.dev/docs/en/next/babel-plugin-transform-react-jsx-self) |
| `@babel/plugin-transform-react-jsx-source` | `7.29.7` | `MIT` | The Babel Team | [@babel/plugin-transform-react-jsx-source](https://babel.dev/docs/en/next/babel-plugin-transform-react-jsx-source) |
| `@babel/template` | `7.29.7` | `MIT` | The Babel Team | [@babel/template](https://babel.dev/docs/en/next/babel-template) |
| `@babel/traverse` | `7.29.12` | `MIT` | The Babel Team | [@babel/traverse](https://babel.dev/docs/en/next/babel-traverse) |
| `@babel/types` | `7.29.11` | `MIT` | The Babel Team | [@babel/types](https://babel.dev/docs/en/next/babel-types) |
| `@esbuild/win32-arm64` | `0.25.12` | `MIT` | The Package Authors | [@esbuild/win32-arm64](https://github.com/evanw/esbuild#readme) |
| `@jridgewell/gen-mapping` | `0.3.13` | `MIT` | Justin Ridgewell | [@jridgewell/gen-mapping](https://github.com/jridgewell/sourcemaps/tree/main/packages/gen-mapping) |
| `@jridgewell/remapping` | `2.3.5` | `MIT` | Justin Ridgewell | [@jridgewell/remapping](https://github.com/jridgewell/sourcemaps/tree/main/packages/remapping) |
| `@jridgewell/resolve-uri` | `3.1.2` | `MIT` | Justin Ridgewell | [@jridgewell/resolve-uri](https://github.com/jridgewell/resolve-uri#readme) |
| `@jridgewell/sourcemap-codec` | `1.6.0` | `MIT` | Justin Ridgewell | [@jridgewell/sourcemap-codec](https://github.com/jridgewell/sourcemaps/tree/main/packages/sourcemap-codec) |
| `@jridgewell/trace-mapping` | `0.3.31` | `MIT` | Justin Ridgewell | [@jridgewell/trace-mapping](https://github.com/jridgewell/sourcemaps/tree/main/packages/trace-mapping) |
| `@rolldown/pluginutils` | `1.0.0-beta.27` | `MIT` | The Package Authors | [@rolldown/pluginutils](https://github.com/rolldown/rolldown#readme) |
| `@rollup/rollup-win32-arm64-msvc` | `4.67.2` | `MIT` | Lukas Taegert-Atkinson | [@rollup/rollup-win32-arm64-msvc](https://rollupjs.org/) |
| `@types/babel__core` | `7.20.5` | `MIT` | The Package Authors | [@types/babel__core](https://github.com/DefinitelyTyped/DefinitelyTyped/tree/master/types/babel__core) |
| `@types/babel__generator` | `7.27.0` | `MIT` | The Package Authors | [@types/babel__generator](https://github.com/DefinitelyTyped/DefinitelyTyped/tree/master/types/babel__generator) |
| `@types/babel__template` | `7.4.4` | `MIT` | The Package Authors | [@types/babel__template](https://github.com/DefinitelyTyped/DefinitelyTyped/tree/master/types/babel__template) |
| `@types/babel__traverse` | `7.28.0` | `MIT` | The Package Authors | [@types/babel__traverse](https://github.com/DefinitelyTyped/DefinitelyTyped/tree/master/types/babel__traverse) |
| `@types/d3-color` | `3.1.3` | `MIT` | The Package Authors | [@types/d3-color](https://github.com/DefinitelyTyped/DefinitelyTyped/tree/master/types/d3-color) |
| `@types/d3-drag` | `3.0.7` | `MIT` | The Package Authors | [@types/d3-drag](https://github.com/DefinitelyTyped/DefinitelyTyped/tree/master/types/d3-drag) |
| `@types/d3-interpolate` | `3.0.4` | `MIT` | The Package Authors | [@types/d3-interpolate](https://github.com/DefinitelyTyped/DefinitelyTyped/tree/master/types/d3-interpolate) |
| `@types/d3-selection` | `3.0.12` | `MIT` | The Package Authors | [@types/d3-selection](https://github.com/DefinitelyTyped/DefinitelyTyped/tree/master/types/d3-selection) |
| `@types/d3-transition` | `3.0.9` | `MIT` | The Package Authors | [@types/d3-transition](https://github.com/DefinitelyTyped/DefinitelyTyped/tree/master/types/d3-transition) |
| `@types/d3-zoom` | `3.0.9` | `MIT` | The Package Authors | [@types/d3-zoom](https://github.com/DefinitelyTyped/DefinitelyTyped/tree/master/types/d3-zoom) |
| `@types/dagre` | `0.7.54` | `MIT` | The Package Authors | [@types/dagre](https://github.com/DefinitelyTyped/DefinitelyTyped/tree/master/types/dagre) |
| `@types/estree` | `1.0.10` | `MIT` | The Package Authors | [@types/estree](https://github.com/DefinitelyTyped/DefinitelyTyped/tree/master/types/estree) |
| `@types/node` | `22.20.5` | `MIT` | The Package Authors | [@types/node](https://github.com/DefinitelyTyped/DefinitelyTyped/tree/master/types/node) |
| `@types/prop-types` | `15.7.15` | `MIT` | The Package Authors | [@types/prop-types](https://github.com/DefinitelyTyped/DefinitelyTyped/tree/master/types/prop-types) |
| `@types/react` | `18.3.31` | `MIT` | The Package Authors | [@types/react](https://github.com/DefinitelyTyped/DefinitelyTyped/tree/master/types/react) |
| `@types/react-dom` | `18.3.7` | `MIT` | The Package Authors | [@types/react-dom](https://github.com/DefinitelyTyped/DefinitelyTyped/tree/master/types/react-dom) |
| `@vitejs/plugin-react` | `4.7.0` | `MIT` | Evan You | [@vitejs/plugin-react](https://github.com/vitejs/vite-plugin-react/tree/main/packages/plugin-react#readme) |
| `@xyflow/react` | `12.12.0` | `MIT` | The Package Authors | [@xyflow/react](https://reactflow.dev) |
| `@xyflow/system` | `0.0.83` | `MIT` | The Package Authors | [@xyflow/system](https://github.com/xyflow/xyflow#readme) |
| `baseline-browser-mapping` | `2.11.34` | `Apache-2.0` | The Package Authors | [baseline-browser-mapping](https://github.com/web-platform-dx/baseline-browser-mapping#readme) |
| `browserslist` | `4.29.5` | `MIT` | Andrey Sitnik | [browserslist](https://github.com/browserslist/browserslist#readme) |
| `caniuse-lite` | `1.0.30001820` | `CC-BY-4.0` | Ben Briggs | [caniuse-lite](https://github.com/browserslist/caniuse-lite#readme) |
| `classcat` | `5.0.5` | `MIT` | Jorge Bucaran | [classcat](https://github.com/jorgebucaran/classcat#readme) |
| `convert-source-map` | `2.0.0` | `MIT` | Thorsten Lorenz | [convert-source-map](https://github.com/thlorenz/convert-source-map) |
| `csstype` | `3.2.3` | `MIT` | Fredrik Nicol | [csstype](https://github.com/frenic/csstype#readme) |
| `d3-color` | `3.1.0` | `ISC` | Mike Bostock | [d3-color](https://d3js.org/d3-color/) |
| `d3-dispatch` | `3.0.1` | `ISC` | Mike Bostock | [d3-dispatch](https://d3js.org/d3-dispatch/) |
| `d3-drag` | `3.0.0` | `ISC` | Mike Bostock | [d3-drag](https://d3js.org/d3-drag/) |
| `d3-ease` | `3.0.1` | `BSD-3-Clause` | Mike Bostock | [d3-ease](https://d3js.org/d3-ease/) |
| `d3-interpolate` | `3.0.1` | `ISC` | Mike Bostock | [d3-interpolate](https://d3js.org/d3-interpolate/) |
| `d3-selection` | `3.0.0` | `ISC` | Mike Bostock | [d3-selection](https://d3js.org/d3-selection/) |
| `d3-timer` | `3.0.1` | `ISC` | Mike Bostock | [d3-timer](https://d3js.org/d3-timer/) |
| `d3-transition` | `3.0.1` | `ISC` | Mike Bostock | [d3-transition](https://d3js.org/d3-transition/) |
| `d3-zoom` | `3.0.0` | `ISC` | Mike Bostock | [d3-zoom](https://d3js.org/d3-zoom/) |
| `dagre` | `0.8.5` | `MIT` | Chris Pettitt | [dagre](https://github.com/dagrejs/dagre#readme) |
| `debug` | `4.4.3` | `MIT` | Josh Junon | [debug](https://github.com/debug-js/debug#readme) |
| `electron-to-chromium` | `1.5.472` | `ISC` | Kilian Valkhof | [electron-to-chromium](https://github.com/Kilian/electron-to-chromium#readme) |
| `esbuild` | `0.25.12` | `MIT` | The Package Authors | [esbuild](https://github.com/evanw/esbuild#readme) |
| `escalade` | `3.2.0` | `MIT` | Luke Edwards | [escalade](https://github.com/lukeed/escalade#readme) |
| `fdir` | `6.5.0` | `MIT` | thecodrr | [fdir](https://github.com/thecodrr/fdir#readme) |
| `gensync` | `1.0.0-beta.2` | `MIT` | Logan Smyth | [gensync](https://github.com/loganfsmyth/gensync) |
| `graphlib` | `2.1.8` | `MIT` | Chris Pettitt | [graphlib](https://github.com/dagrejs/graphlib#readme) |
| `js-tokens` | `4.0.0` | `MIT` | Simon Lydell | [js-tokens](https://github.com/lydell/js-tokens#readme) |
| `jsesc` | `3.1.0` | `MIT` | Mathias Bynens | [jsesc](https://mths.be/jsesc) |
| `json5` | `2.2.3` | `MIT` | Aseem Kishore | [json5](http://json5.org/) |
| `lodash` | `4.18.1` | `MIT` | John-David Dalton | [lodash](https://lodash.com/) |
| `loose-envify` | `1.4.0` | `MIT` | Andres Suarez | [loose-envify](https://github.com/zertosh/loose-envify) |
| `lru-cache` | `5.1.1` | `ISC` | Isaac Z. Schlueter | [lru-cache](https://github.com/isaacs/node-lru-cache#readme) |
| `lucide-react` | `0.475.0` | `ISC` | Eric Fennis | [lucide-react](https://lucide.dev) |
| `ms` | `2.1.3` | `MIT` | The Package Authors | [ms](https://github.com/vercel/ms#readme) |
| `nanoid` | `3.3.20` | `MIT` | Andrey Sitnik | [nanoid](https://github.com/ai/nanoid#readme) |
| `node-releases` | `2.0.63` | `MIT` | Sergey Rubanov | [node-releases](https://github.com/chicoxyzzy/node-releases#readme) |
| `picocolors` | `1.1.1` | `ISC` | Alexey Raspopov | [picocolors](https://github.com/alexeyraspopov/picocolors#readme) |
| `picomatch` | `4.0.7` | `MIT` | Jon Schlinkert | [picomatch](https://github.com/micromatch/picomatch) |
| `postcss` | `8.5.32` | `MIT` | Andrey Sitnik | [postcss](https://postcss.org/) |
| `react` | `18.3.1` | `MIT` | The Package Authors | [react](https://reactjs.org/) |
| `react-dom` | `18.3.1` | `MIT` | The Package Authors | [react-dom](https://reactjs.org/) |
| `react-refresh` | `0.17.0` | `MIT` | The Package Authors | [react-refresh](https://react.dev/) |
| `rollup` | `4.67.2` | `MIT` | Rich Harris | [rollup](https://rollupjs.org/) |
| `scheduler` | `0.23.2` | `MIT` | The Package Authors | [scheduler](https://reactjs.org/) |
| `semver` | `6.3.1` | `ISC` | GitHub Inc. | [semver](https://github.com/npm/node-semver#readme) |
| `source-map-js` | `1.2.2` | `BSD-3-Clause` | Valentin 7rulnik Semirulnik | [source-map-js](https://github.com/7rulnik/source-map-js) |
| `tinyglobby` | `0.2.17` | `MIT` | Superchupu | [tinyglobby](https://superchupu.dev/tinyglobby) |
| `tsx` | `4.23.15` | `MIT` | Hiroki Osame | [tsx](https://tsx.hirok.io) |
| `typescript` | `5.9.3` | `Apache-2.0` | Microsoft Corp. | [typescript](https://www.typescriptlang.org/) |
| `undici-types` | `6.21.0` | `MIT` | The Package Authors | [undici-types](https://undici.nodejs.org) |
| `update-browserslist-db` | `1.3.4` | `MIT` | Andrey Sitnik | [update-browserslist-db](https://github.com/browserslist/update-db#readme) |
| `use-sync-external-store` | `1.7.0` | `MIT` | The Package Authors | [use-sync-external-store](https://github.com/react/react#readme) |
| `vite` | `6.4.5` | `MIT` | Evan You | [vite](https://vite.dev) |
| `vite-plugin-singlefile` | `2.3.4` | `MIT` | richard@tallent.us | [vite-plugin-singlefile](https://github.com/richardtallent/vite-plugin-singlefile/tree/main/#readme) |
| `yallist` | `3.1.1` | `ISC` | Isaac Z. Schlueter | [yallist](https://github.com/isaacs/yallist#readme) |
| `zustand` | `4.5.7` | `MIT` | Paul Henschel | [zustand](https://github.com/pmndrs/zustand) |

---

## 3. VS Code Extension Dependencies

The following packages are utilized within the AgentLoupe VS Code Extension (`editors/vscode/`):

### Production Runtime Dependencies (Shipped in `.vsix`)

| Package | Version | SPDX License | Author / Maintainer | Project Link |
| :--- | :--- | :--- | :--- | :--- |
| `ws` | `^8.18.0` | `MIT` | Einar Otto Stangvik | [ws](https://github.com/websockets/ws) |

### Development and Tooling Dependencies

| Package | Version | SPDX License | Author / Maintainer | Project Link |
| :--- | :--- | :--- | :--- | :--- |
| `@azu/format-text` | `1.0.2` | `BSD-3-Clause` | azu | [@azu/format-text](https://github.com/azu/format-text#readme) |
| `@azu/style-format` | `1.0.1` | `WTFPL` | azu | [@azu/style-format](https://github.com/azu/style-format#readme) |
| `@azure/abort-controller` | `2.2.0` | `MIT` | Microsoft Corporation | [@azure/abort-controller](https://github.com/Azure/azure-sdk-for-js/tree/main/sdk/core/abort-controller/README.md) |
| `@azure/core-auth` | `1.11.0` | `MIT` | Microsoft Corporation | [@azure/core-auth](https://github.com/Azure/azure-sdk-for-js/tree/main/sdk/core/core-auth/README.md) |
| `@azure/core-client` | `1.11.2` | `MIT` | Microsoft Corporation | [@azure/core-client](https://github.com/Azure/azure-sdk-for-js/blob/main/sdk/core/core-client/) |
| `@azure/core-process` | `1.0.0` | `MIT` | Microsoft Corporation | [@azure/core-process](https://github.com/Azure/azure-sdk-for-js/tree/main/sdk/core/core-process) |
| `@azure/core-rest-pipeline` | `1.25.0` | `MIT` | Microsoft Corporation | [@azure/core-rest-pipeline](https://github.com/Azure/azure-sdk-for-js/tree/main/sdk/core/core-rest-pipeline/README.md) |
| `@azure/core-tracing` | `1.4.0` | `MIT` | Microsoft Corporation | [@azure/core-tracing](https://github.com/Azure/azure-sdk-for-js/blob/main/sdk/core/core-tracing/README.md) |
| `@azure/core-util` | `1.14.0` | `MIT` | Microsoft Corporation | [@azure/core-util](https://github.com/Azure/azure-sdk-for-js/blob/main/sdk/core/core-util/) |
| `@azure/identity` | `4.14.1` | `MIT` | Microsoft Corporation | [@azure/identity](https://github.com/Azure/azure-sdk-for-js/tree/main/sdk/identity/identity/README.md) |
| `@azure/logger` | `1.4.0` | `MIT` | Microsoft Corporation | [@azure/logger](https://github.com/Azure/azure-sdk-for-js/tree/main/sdk/core/logger/README.md) |
| `@azure/msal-browser` | `5.29.0` | `MIT` | Microsoft | [@azure/msal-browser](https://github.com/AzureAD/microsoft-authentication-library-for-js#readme) |
| `@azure/msal-common` | `16.16.1` | `MIT` | Microsoft | [@azure/msal-common](https://github.com/AzureAD/microsoft-authentication-library-for-js#readme) |
| `@azure/msal-node` | `7.2.1` | `MIT` | Microsoft | [@azure/msal-node](https://github.com/AzureAD/microsoft-authentication-library-for-js#readme) |
| `@babel/code-frame` | `7.29.7` | `MIT` | The Babel Team | [@babel/code-frame](https://babel.dev/docs/en/next/babel-code-frame) |
| `@babel/helper-validator-identifier` | `7.29.7` | `MIT` | The Babel Team | [@babel/helper-validator-identifier](https://github.com/babel/babel#readme) |
| `@esbuild/win32-arm64` | `0.24.2` | `MIT` | The Package Authors | [@esbuild/win32-arm64](https://github.com/evanw/esbuild#readme) |
| `@inquirer/ansi` | `1.0.2` | `MIT` | Simon Boudrias | [@inquirer/ansi](https://github.com/SBoudrias/Inquirer.js/blob/main/packages/ansi/README.md) |
| `@inquirer/checkbox` | `4.3.2` | `MIT` | Simon Boudrias | [@inquirer/checkbox](https://github.com/SBoudrias/Inquirer.js/blob/main/packages/checkbox/README.md) |
| `@inquirer/confirm` | `5.1.21` | `MIT` | Simon Boudrias | [@inquirer/confirm](https://github.com/SBoudrias/Inquirer.js/blob/main/packages/confirm/README.md) |
| `@inquirer/core` | `10.3.2` | `MIT` | Simon Boudrias | [@inquirer/core](https://github.com/SBoudrias/Inquirer.js/blob/main/packages/core/README.md) |
| `@inquirer/editor` | `4.2.23` | `MIT` | Simon Boudrias | [@inquirer/editor](https://github.com/SBoudrias/Inquirer.js/blob/main/packages/editor/README.md) |
| `@inquirer/expand` | `4.0.23` | `MIT` | Simon Boudrias | [@inquirer/expand](https://github.com/SBoudrias/Inquirer.js/blob/main/packages/expand/README.md) |
| `@inquirer/external-editor` | `1.0.3` | `MIT` | Simon Boudrias | [@inquirer/external-editor](https://github.com/SBoudrias/Inquirer.js/blob/main/packages/external-editor/README.md) |
| `@inquirer/figures` | `1.0.15` | `MIT` | Simon Boudrias | [@inquirer/figures](https://github.com/SBoudrias/Inquirer.js#readme) |
| `@inquirer/input` | `4.3.1` | `MIT` | Simon Boudrias | [@inquirer/input](https://github.com/SBoudrias/Inquirer.js/blob/main/packages/input/README.md) |
| `@inquirer/number` | `3.0.23` | `MIT` | Simon Boudrias | [@inquirer/number](https://github.com/SBoudrias/Inquirer.js/blob/main/packages/number/README.md) |
| `@inquirer/password` | `4.0.23` | `MIT` | Simon Boudrias | [@inquirer/password](https://github.com/SBoudrias/Inquirer.js/blob/main/packages/password/README.md) |
| `@inquirer/prompts` | `7.10.1` | `MIT` | Simon Boudrias | [@inquirer/prompts](https://github.com/SBoudrias/Inquirer.js/blob/main/packages/prompts/README.md) |
| `@inquirer/rawlist` | `4.1.11` | `MIT` | Simon Boudrias | [@inquirer/rawlist](https://github.com/SBoudrias/Inquirer.js/blob/main/packages/rawlist/README.md) |
| `@inquirer/search` | `3.2.2` | `MIT` | Simon Boudrias | [@inquirer/search](https://github.com/SBoudrias/Inquirer.js/blob/main/packages/search/README.md) |
| `@inquirer/select` | `4.4.2` | `MIT` | Simon Boudrias | [@inquirer/select](https://github.com/SBoudrias/Inquirer.js/blob/main/packages/select/README.md) |
| `@inquirer/type` | `3.0.10` | `MIT` | Simon Boudrias | [@inquirer/type](https://github.com/SBoudrias/Inquirer.js#readme) |
| `@napi-rs/keyring` | `1.3.0` | `MIT` | The Package Authors | [@napi-rs/keyring](https://github.com/Brooooooklyn/keyring-node#readme) |
| `@napi-rs/keyring-win32-arm64-msvc` | `1.3.0` | `MIT` | The Package Authors | [@napi-rs/keyring-win32-arm64-msvc](https://github.com/Brooooooklyn/keyring-node#readme) |
| `@node-rs/crc32` | `1.10.8` | `MIT` | LongYinan | [@node-rs/crc32](https://github.com/napi-rs/node-rs) |
| `@node-rs/crc32-win32-arm64-msvc` | `1.10.8` | `MIT` | LongYinan | [@node-rs/crc32-win32-arm64-msvc](https://github.com/napi-rs/node-rs) |
| `@nodelib/fs.scandir` | `2.1.5` | `MIT` | The Package Authors | [@nodelib/fs.scandir](https://github.com/nodelib/nodelib/tree/master#readme) |
| `@nodelib/fs.stat` | `2.0.5` | `MIT` | The Package Authors | [@nodelib/fs.stat](https://github.com/nodelib/nodelib/tree/master#readme) |
| `@nodelib/fs.walk` | `1.2.8` | `MIT` | The Package Authors | [@nodelib/fs.walk](https://github.com/nodelib/nodelib/tree/master#readme) |
| `@secretlint/config-creator` | `10.2.2` | `MIT` | azu | [@secretlint/config-creator](https://github.com/secretlint/secretlint/tree/master/packages/@secretlint/config-creator/) |
| `@secretlint/config-loader` | `10.2.2` | `MIT` | azu | [@secretlint/config-loader](https://github.com/secretlint/secretlint/tree/master/packages/@secretlint/config-loader/) |
| `@secretlint/core` | `10.2.2` | `MIT` | azu | [@secretlint/core](https://github.com/secretlint/secretlint/tree/master/packages/@secretlint/core/) |
| `@secretlint/formatter` | `10.2.2` | `MIT` | azu | [@secretlint/formatter](https://github.com/secretlint/secretlint/tree/master/packages/@secretlint/formatter/) |
| `@secretlint/node` | `10.2.2` | `MIT` | azu | [@secretlint/node](https://github.com/secretlint/secretlint/tree/master/packages/@secretlint/node/) |
| `@secretlint/profiler` | `10.2.2` | `MIT` | azu | [@secretlint/profiler](https://github.com/secretlint/secretlint/tree/master/packages/@secretlint/profiler/) |
| `@secretlint/resolver` | `10.2.2` | `MIT` | azu | [@secretlint/resolver](https://github.com/secretlint/secretlint/tree/master/packages/@secretlint/resolver/) |
| `@secretlint/secretlint-formatter-sarif` | `10.2.2` | `MIT` | azu | [@secretlint/secretlint-formatter-sarif](https://github.com/secretlint/secretlint/tree/master/packages/@secretlint/secretlint-formatter-sarif/) |
| `@secretlint/secretlint-rule-no-dotenv` | `10.2.2` | `MIT` | Munieru | [@secretlint/secretlint-rule-no-dotenv](https://github.com/secretlint/secretlint/tree/master/packages/@secretlint/secretlint-rule-no-dotenv/) |
| `@secretlint/secretlint-rule-preset-recommend` | `10.2.2` | `MIT` | azu | [@secretlint/secretlint-rule-preset-recommend](https://github.com/secretlint/secretlint/tree/master/packages/@secretlint/secretlint-rule-preset-recommend/) |
| `@secretlint/source-creator` | `10.2.2` | `MIT` | azu | [@secretlint/source-creator](https://github.com/secretlint/secretlint/tree/master/packages/@secretlint/source-creator/) |
| `@secretlint/types` | `10.2.2` | `MIT` | azu | [@secretlint/types](https://github.com/secretlint/secretlint/tree/master/packages/@secretlint/types/) |
| `@sindresorhus/merge-streams` | `2.3.0` | `MIT` | Sindre Sorhus | [@sindresorhus/merge-streams](https://github.com/sindresorhus/merge-streams#readme) |
| `@textlint/ast-node-types` | `15.8.0` | `MIT` | azu | [@textlint/ast-node-types](https://github.com/textlint/textlint#readme) |
| `@textlint/linter-formatter` | `15.8.0` | `MIT` | azu | [@textlint/linter-formatter](https://github.com/textlint/textlint/tree/master/packages/@textlint/linter-formatter) |
| `@textlint/module-interop` | `15.8.0` | `MIT` | azu | [@textlint/module-interop](https://github.com/textlint/textlint/tree/master/packages/@textlint/module-interop/) |
| `@textlint/resolver` | `15.8.0` | `MIT` | azu | [@textlint/resolver](https://github.com/textlint/textlint/tree/master/packages/@textlint/resolver/) |
| `@textlint/types` | `15.8.0` | `MIT` | azu | [@textlint/types](https://github.com/textlint/textlint/tree/master/packages/@textlint/types/) |
| `@types/node` | `20.19.43` | `MIT` | The Package Authors | [@types/node](https://github.com/DefinitelyTyped/DefinitelyTyped/tree/master/types/node) |
| `@types/normalize-package-data` | `2.4.4` | `MIT` | The Package Authors | [@types/normalize-package-data](https://github.com/DefinitelyTyped/DefinitelyTyped/tree/master/types/normalize-package-data) |
| `@types/sarif` | `2.1.7` | `MIT` | The Package Authors | [@types/sarif](https://github.com/DefinitelyTyped/DefinitelyTyped/tree/master/types/sarif) |
| `@types/vscode` | `1.145.0` | `MIT` | The Package Authors | [@types/vscode](https://github.com/DefinitelyTyped/DefinitelyTyped/tree/master/types/vscode) |
| `@types/ws` | `8.18.2` | `MIT` | The Package Authors | [@types/ws](https://github.com/DefinitelyTyped/DefinitelyTyped/tree/master/types/ws) |
| `@typespec/ts-http-runtime` | `0.3.10` | `MIT` | Microsoft Corporation | [@typespec/ts-http-runtime](https://github.com/Azure/azure-sdk-for-js/tree/main/sdk/core/ts-http-runtime/README.md) |
| `@vscode/vsce` | `3.9.2` | `MIT` | Microsoft Corporation | [@vscode/vsce](https://code.visualstudio.com) |
| `@vscode/vsce-sign` | `2.1.0` | `Unknown` | Microsoft | [@vscode/vsce-sign](https://github.com/Microsoft/node-vsce-sign) |
| `@vscode/vsce-sign-win32-arm64` | `2.0.6` | `Unknown` | Microsoft | [@vscode/vsce-sign-win32-arm64](https://github.com/Microsoft/node-vscode-sign) |
| `agent-base` | `9.0.0` | `MIT` | Nathan Rajlich | [agent-base](https://github.com/TooTallNate/proxy-agents#readme) |
| `ajv` | `8.20.0` | `MIT` | Evgeny Poberezkin | [ajv](https://ajv.js.org) |
| `ansi-escapes` | `7.3.0` | `MIT` | Sindre Sorhus | [ansi-escapes](https://github.com/sindresorhus/ansi-escapes#readme) |
| `ansi-regex` | `5.0.1` | `MIT` | Sindre Sorhus | [ansi-regex](https://github.com/chalk/ansi-regex#readme) |
| `ansi-styles` | `4.3.0` | `MIT` | Sindre Sorhus | [ansi-styles](https://github.com/chalk/ansi-styles#readme) |
| `argparse` | `2.0.1` | `Python-2.0` | The Package Authors | [argparse](https://github.com/nodeca/argparse#readme) |
| `astral-regex` | `2.0.0` | `MIT` | Kevin Mårtensson | [astral-regex](https://github.com/kevva/astral-regex#readme) |
| `asynckit` | `0.4.0` | `MIT` | Alex Indigo | [asynckit](https://github.com/alexindigo/asynckit#readme) |
| `azure-devops-node-api` | `12.5.0` | `MIT` | Microsoft Corporation | [azure-devops-node-api](https://github.com/Microsoft/azure-devops-node-api#readme) |
| `balanced-match` | `4.0.4` | `MIT` | The Package Authors | [balanced-match](https://github.com/juliangruber/balanced-match#readme) |
| `base64-js` | `1.5.1` | `MIT` | T. Jameson Little | [base64-js](https://github.com/beatgammit/base64-js) |
| `binaryextensions` | `6.11.0` | `Artistic-2.0` | Benjamin Lupton | [binaryextensions](https://github.com/bevry/binaryextensions) |
| `bl` | `4.1.0` | `MIT` | The Package Authors | [bl](https://github.com/rvagg/bl) |
| `boolbase` | `1.0.0` | `ISC` | Felix Boehm | [boolbase](https://github.com/fb55/boolbase) |
| `boundary` | `2.0.0` | `BSD-2-Clause` | Yusuke SUZUKI | [boundary](https://github.com/textlint/boundary) |
| `brace-expansion` | `5.0.12` | `MIT` | The Package Authors | [brace-expansion](https://github.com/juliangruber/brace-expansion#readme) |
| `braces` | `3.0.3` | `MIT` | Jon Schlinkert | [braces](https://github.com/micromatch/braces) |
| `buffer` | `5.7.1` | `MIT` | Feross Aboukhadijeh | [buffer](https://github.com/feross/buffer) |
| `buffer-crc32` | `0.2.13` | `MIT` | Brian J. Brennan | [buffer-crc32](https://github.com/brianloveswords/buffer-crc32) |
| `buffer-equal-constant-time` | `1.0.1` | `BSD-3-Clause` | GoInstant Inc., a salesforce.com company | [buffer-equal-constant-time](https://github.com/goinstant/buffer-equal-constant-time#readme) |
| `bundle-name` | `4.1.1` | `MIT` | Sindre Sorhus | [bundle-name](https://github.com/sindresorhus/bundle-name#readme) |
| `call-bind-apply-helpers` | `1.0.2` | `MIT` | Jordan Harband | [call-bind-apply-helpers](https://github.com/ljharb/call-bind-apply-helpers#readme) |
| `call-bound` | `1.0.4` | `MIT` | Jordan Harband | [call-bound](https://github.com/ljharb/call-bound#readme) |
| `chalk` | `4.1.2` | `MIT` | The Package Authors | [chalk](https://github.com/chalk/chalk#readme) |
| `chardet` | `2.2.0` | `MIT` | Dmitry Shirokov | [chardet](https://github.com/runk/node-chardet) |
| `cheerio` | `1.2.0` | `MIT` | Matt Mueller | [cheerio](https://cheerio.js.org/) |
| `cheerio-select` | `2.1.0` | `BSD-2-Clause` | Felix Boehm | [cheerio-select](https://github.com/cheeriojs/cheerio-select#readme) |
| `chownr` | `1.1.4` | `ISC` | Isaac Z. Schlueter | [chownr](https://github.com/isaacs/chownr#readme) |
| `ci-info` | `4.5.0` | `MIT` | Thomas Watson Steen | [ci-info](https://github.com/watson/ci-info) |
| `cli-width` | `4.1.0` | `ISC` | Ilya Radchenko | [cli-width](https://github.com/knownasilya/cli-width) |
| `cockatiel` | `3.2.1` | `MIT` | Connor Peet | [cockatiel](https://github.com/connor4312/cockatiel#readme) |
| `color-convert` | `2.0.1` | `MIT` | Heather Arthur | [color-convert](https://github.com/Qix-/color-convert#readme) |
| `color-name` | `1.1.4` | `MIT` | DY | [color-name](https://github.com/colorjs/color-name) |
| `combined-stream` | `1.0.8` | `MIT` | Felix Geisendörfer | [combined-stream](https://github.com/felixge/node-combined-stream) |
| `commander` | `12.1.0` | `MIT` | TJ Holowaychuk | [commander](https://github.com/tj/commander.js#readme) |
| `cross-keychain` | `1.1.0` | `MIT` | Martin Garcia | [cross-keychain](https://github.com/magarcia/cross-keychain#readme) |
| `css-select` | `5.2.2` | `BSD-2-Clause` | Felix Boehm | [css-select](https://github.com/fb55/css-select#readme) |
| `css-what` | `6.2.2` | `BSD-2-Clause` | Felix Böhm | [css-what](https://github.com/fb55/css-what#readme) |
| `debug` | `4.4.3` | `MIT` | Josh Junon | [debug](https://github.com/debug-js/debug#readme) |
| `decompress-response` | `6.0.0` | `MIT` | Sindre Sorhus | [decompress-response](https://github.com/sindresorhus/decompress-response#readme) |
| `deep-extend` | `0.6.0` | `MIT` | Viacheslav Lotsmanov | [deep-extend](https://github.com/unclechu/node-deep-extend) |
| `default-browser` | `5.5.1` | `MIT` | Sindre Sorhus | [default-browser](https://github.com/sindresorhus/default-browser#readme) |
| `default-browser-id` | `5.0.1` | `MIT` | Sindre Sorhus | [default-browser-id](https://github.com/sindresorhus/default-browser-id#readme) |
| `define-data-property` | `1.1.4` | `MIT` | Jordan Harband | [define-data-property](https://github.com/ljharb/define-data-property#readme) |
| `define-lazy-prop` | `3.0.0` | `MIT` | Sindre Sorhus | [define-lazy-prop](https://github.com/sindresorhus/define-lazy-prop#readme) |
| `define-properties` | `1.2.1` | `MIT` | Jordan Harband | [define-properties](https://github.com/ljharb/define-properties#readme) |
| `delayed-stream` | `1.0.0` | `MIT` | Felix Geisendörfer | [delayed-stream](https://github.com/felixge/node-delayed-stream) |
| `detect-libc` | `2.1.2` | `Apache-2.0` | Lovell Fuller | [detect-libc](https://github.com/lovell/detect-libc#readme) |
| `dom-serializer` | `2.0.0` | `MIT` | Felix Boehm | [dom-serializer](https://github.com/cheeriojs/dom-serializer#readme) |
| `domelementtype` | `2.3.0` | `BSD-2-Clause` | Felix Boehm | [domelementtype](https://github.com/fb55/domelementtype#readme) |
| `domhandler` | `5.0.3` | `BSD-2-Clause` | Felix Boehm | [domhandler](https://github.com/fb55/domhandler#readme) |
| `domutils` | `3.2.2` | `BSD-2-Clause` | Felix Boehm | [domutils](https://github.com/fb55/domutils#readme) |
| `dunder-proto` | `1.0.1` | `MIT` | Jordan Harband | [dunder-proto](https://github.com/es-shims/dunder-proto#readme) |
| `ecdsa-sig-formatter` | `1.0.11` | `Apache-2.0` | D2L Corporation | [ecdsa-sig-formatter](https://github.com/Brightspace/node-ecdsa-sig-formatter#readme) |
| `editions` | `6.22.0` | `Artistic-2.0` | Benjamin Lupton | [editions](https://github.com/bevry/editions) |
| `emoji-regex` | `8.0.0` | `MIT` | Mathias Bynens | [emoji-regex](https://mths.be/emoji-regex) |
| `encoding-sniffer` | `0.2.1` | `MIT` | Felix Boehm | [encoding-sniffer](https://github.com/fb55/encoding-sniffer#readme) |
| `end-of-stream` | `1.4.5` | `MIT` | Mathias Buus | [end-of-stream](https://github.com/mafintosh/end-of-stream) |
| `entities` | `4.5.0` | `BSD-2-Clause` | Felix Boehm | [entities](https://github.com/fb55/entities#readme) |
| `environment` | `1.1.0` | `MIT` | Sindre Sorhus | [environment](https://github.com/sindresorhus/environment#readme) |
| `es-define-property` | `1.0.1` | `MIT` | Jordan Harband | [es-define-property](https://github.com/ljharb/es-define-property#readme) |
| `es-errors` | `1.3.0` | `MIT` | Jordan Harband | [es-errors](https://github.com/ljharb/es-errors#readme) |
| `es-object-atoms` | `1.1.2` | `MIT` | Jordan Harband | [es-object-atoms](https://github.com/ljharb/es-object-atoms#readme) |
| `es-set-tostringtag` | `2.1.0` | `MIT` | Jordan Harband | [es-set-tostringtag](https://github.com/es-shims/es-set-tostringtag#readme) |
| `esbuild` | `0.24.2` | `MIT` | The Package Authors | [esbuild](https://github.com/evanw/esbuild#readme) |
| `expand-template` | `2.0.3` | `(MIT OR WTFPL)` | LM | [expand-template](https://github.com/ralphtheninja/expand-template) |
| `fast-deep-equal` | `3.1.3` | `MIT` | Evgeny Poberezkin | [fast-deep-equal](https://github.com/epoberezkin/fast-deep-equal#readme) |
| `fast-glob` | `3.3.3` | `MIT` | Denis Malinochkin | [fast-glob](https://github.com/mrmlnc/fast-glob#readme) |
| `fast-uri` | `3.1.9` | `BSD-3-Clause` | Vincent Le Goff | [fast-uri](https://github.com/fastify/fast-uri) |
| `fastq` | `1.20.3` | `ISC` | Matteo Collina | [fastq](https://github.com/mcollina/fastq#readme) |
| `fdir` | `6.5.0` | `MIT` | thecodrr | [fdir](https://github.com/thecodrr/fdir#readme) |
| `fill-range` | `7.1.1` | `MIT` | Jon Schlinkert | [fill-range](https://github.com/jonschlinkert/fill-range) |
| `form-data` | `4.0.6` | `MIT` | Felix Geisendörfer | [form-data](https://github.com/form-data/form-data#readme) |
| `fs-constants` | `1.0.0` | `MIT` | Mathias Buus | [fs-constants](https://github.com/mafintosh/fs-constants) |
| `fs-extra` | `11.4.1` | `MIT` | JP Richardson | [fs-extra](https://github.com/jprichardson/node-fs-extra) |
| `function-bind` | `1.1.2` | `MIT` | Raynos | [function-bind](https://github.com/Raynos/function-bind) |
| `get-intrinsic` | `1.3.0` | `MIT` | Jordan Harband | [get-intrinsic](https://github.com/ljharb/get-intrinsic#readme) |
| `get-proto` | `1.0.1` | `MIT` | Jordan Harband | [get-proto](https://github.com/ljharb/get-proto#readme) |
| `github-from-package` | `0.0.0` | `MIT` | James Halliday | [github-from-package](https://github.com/substack/github-from-package) |
| `glob` | `13.0.7` | `BlueOak-1.0.0` | Isaac Z. Schlueter | [glob](https://github.com/isaacs/node-glob#readme) |
| `glob-parent` | `5.1.2` | `ISC` | Gulp Team | [glob-parent](https://github.com/gulpjs/glob-parent#readme) |
| `globalthis` | `1.0.4` | `MIT` | Jordan Harband | [globalthis](https://github.com/ljharb/System.global#readme) |
| `globby` | `14.1.0` | `MIT` | Sindre Sorhus | [globby](https://github.com/sindresorhus/globby#readme) |
| `gopd` | `1.2.0` | `MIT` | Jordan Harband | [gopd](https://github.com/ljharb/gopd#readme) |
| `graceful-fs` | `4.2.11` | `ISC` | The Package Authors | [graceful-fs](https://github.com/isaacs/node-graceful-fs#readme) |
| `has-flag` | `4.0.0` | `MIT` | Sindre Sorhus | [has-flag](https://github.com/sindresorhus/has-flag#readme) |
| `has-property-descriptors` | `1.0.2` | `MIT` | Jordan Harband | [has-property-descriptors](https://github.com/inspect-js/has-property-descriptors#readme) |
| `has-symbols` | `1.1.0` | `MIT` | Jordan Harband | [has-symbols](https://github.com/ljharb/has-symbols#readme) |
| `has-tostringtag` | `1.0.2` | `MIT` | Jordan Harband | [has-tostringtag](https://github.com/inspect-js/has-tostringtag#readme) |
| `hasown` | `2.0.4` | `MIT` | Jordan Harband | [hasown](https://github.com/inspect-js/hasOwn#readme) |
| `hosted-git-info` | `4.1.0` | `ISC` | GitHub Inc. | [hosted-git-info](https://github.com/npm/hosted-git-info) |
| `htmlparser2` | `10.1.0` | `MIT` | Felix Boehm | [htmlparser2](https://github.com/fb55/htmlparser2#readme) |
| `http-proxy-agent` | `9.1.0` | `MIT` | Nathan Rajlich | [http-proxy-agent](https://github.com/TooTallNate/proxy-agents#readme) |
| `https-proxy-agent` | `9.1.0` | `MIT` | Nathan Rajlich | [https-proxy-agent](https://github.com/TooTallNate/proxy-agents#readme) |
| `iconv-lite` | `0.6.3` | `MIT` | Alexander Shtuchkin | [iconv-lite](https://github.com/pillarjs/iconv-lite) |
| `ieee754` | `1.2.1` | `BSD-3-Clause` | Feross Aboukhadijeh | [ieee754](https://github.com/feross/ieee754#readme) |
| `ignore` | `7.0.14` | `MIT` | kael | [ignore](https://github.com/kaelzhang/node-ignore#readme) |
| `index-to-position` | `1.2.0` | `MIT` | Sindre Sorhus | [index-to-position](https://github.com/sindresorhus/index-to-position#readme) |
| `inherits` | `2.0.4` | `ISC` | The Package Authors | [inherits](https://github.com/isaacs/inherits#readme) |
| `ini` | `1.3.8` | `ISC` | Isaac Z. Schlueter | [ini](https://github.com/isaacs/ini#readme) |
| `is-docker` | `3.0.0` | `MIT` | Sindre Sorhus | [is-docker](https://github.com/sindresorhus/is-docker#readme) |
| `is-extglob` | `2.1.1` | `MIT` | Jon Schlinkert | [is-extglob](https://github.com/jonschlinkert/is-extglob) |
| `is-fullwidth-code-point` | `3.0.0` | `MIT` | Sindre Sorhus | [is-fullwidth-code-point](https://github.com/sindresorhus/is-fullwidth-code-point#readme) |
| `is-glob` | `4.0.3` | `MIT` | Jon Schlinkert | [is-glob](https://github.com/micromatch/is-glob) |
| `is-in-ssh` | `1.0.0` | `MIT` | Sindre Sorhus | [is-in-ssh](https://github.com/sindresorhus/is-in-ssh#readme) |
| `is-inside-container` | `1.0.0` | `MIT` | Sindre Sorhus | [is-inside-container](https://github.com/sindresorhus/is-inside-container#readme) |
| `is-it-type` | `5.1.3` | `MIT` | Overlook Motel | [is-it-type](https://github.com/overlookmotel/is-it-type#readme) |
| `is-number` | `7.0.0` | `MIT` | Jon Schlinkert | [is-number](https://github.com/jonschlinkert/is-number) |
| `is-wsl` | `3.1.1` | `MIT` | Sindre Sorhus | [is-wsl](https://github.com/sindresorhus/is-wsl#readme) |
| `istextorbinary` | `9.5.0` | `Artistic-2.0` | Benjamin Lupton | [istextorbinary](https://github.com/bevry/istextorbinary) |
| `js-tokens` | `4.0.0` | `MIT` | Simon Lydell | [js-tokens](https://github.com/lydell/js-tokens#readme) |
| `js-yaml` | `4.3.2` | `MIT` | Vladimir Zapparov | [js-yaml](https://github.com/nodeca/js-yaml#readme) |
| `json-schema-traverse` | `1.0.0` | `MIT` | Evgeny Poberezkin | [json-schema-traverse](https://github.com/epoberezkin/json-schema-traverse#readme) |
| `json5` | `2.2.3` | `MIT` | Aseem Kishore | [json5](http://json5.org/) |
| `jsonc-parser` | `3.3.1` | `MIT` | Microsoft Corporation | [jsonc-parser](https://github.com/microsoft/node-jsonc-parser#readme) |
| `jsonfile` | `6.2.1` | `MIT` | JP Richardson | [jsonfile](https://github.com/jprichardson/node-jsonfile#readme) |
| `jsonwebtoken` | `9.0.3` | `MIT` | auth0 | [jsonwebtoken](https://github.com/auth0/node-jsonwebtoken#readme) |
| `jwa` | `2.0.1` | `MIT` | Brian J. Brennan | [jwa](https://github.com/brianloveswords/node-jwa#readme) |
| `jws` | `4.0.1` | `MIT` | Brian J Brennan | [jws](https://github.com/brianloveswords/node-jws#readme) |
| `keytar` | `7.9.0` | `MIT` | The Package Authors | [keytar](http://atom.github.io/node-keytar) |
| `leven` | `3.1.0` | `MIT` | Sindre Sorhus | [leven](https://github.com/sindresorhus/leven#readme) |
| `linkify-it` | `5.0.2` | `MIT` | The Package Authors | [linkify-it](https://github.com/markdown-it/linkify-it#readme) |
| `lodash` | `4.18.1` | `MIT` | John-David Dalton | [lodash](https://lodash.com/) |
| `lodash.includes` | `4.3.0` | `MIT` | John-David Dalton | [lodash.includes](https://lodash.com/) |
| `lodash.isboolean` | `3.0.3` | `MIT` | John-David Dalton | [lodash.isboolean](https://lodash.com/) |
| `lodash.isinteger` | `4.0.4` | `MIT` | John-David Dalton | [lodash.isinteger](https://lodash.com/) |
| `lodash.isnumber` | `3.0.3` | `MIT` | John-David Dalton | [lodash.isnumber](https://lodash.com/) |
| `lodash.isplainobject` | `4.0.6` | `MIT` | John-David Dalton | [lodash.isplainobject](https://lodash.com/) |
| `lodash.isstring` | `4.0.1` | `MIT` | John-David Dalton | [lodash.isstring](https://lodash.com/) |
| `lodash.once` | `4.1.1` | `MIT` | John-David Dalton | [lodash.once](https://lodash.com/) |
| `lru-cache` | `6.0.0` | `ISC` | Isaac Z. Schlueter | [lru-cache](https://github.com/isaacs/node-lru-cache#readme) |
| `lru-cache` | `11.5.3` | `BlueOak-1.0.0` | Isaac Z. Schlueter | [lru-cache](https://github.com/isaacs/node-lru-cache#readme) |
| `markdown-it` | `14.3.3` | `MIT` | The Package Authors | [markdown-it](https://github.com/markdown-it/markdown-it#readme) |
| `marked` | `18.1.3` | `MIT` | Christopher Jeffrey | [marked](https://marked.js.org) |
| `math-intrinsics` | `1.1.0` | `MIT` | Jordan Harband | [math-intrinsics](https://github.com/es-shims/math-intrinsics#readme) |
| `mdurl` | `2.1.0` | `MIT` | The Package Authors | [mdurl](https://github.com/markdown-it/mdurl#readme) |
| `meow` | `14.1.0` | `MIT` | Sindre Sorhus | [meow](https://github.com/sindresorhus/meow#readme) |
| `merge2` | `1.4.1` | `MIT` | The Package Authors | [merge2](https://github.com/teambition/merge2) |
| `micromatch` | `4.0.8` | `MIT` | Jon Schlinkert | [micromatch](https://github.com/micromatch/micromatch) |
| `mime` | `1.6.0` | `MIT` | Robert Kieffer | [mime](https://github.com/broofa/node-mime#readme) |
| `mime-db` | `1.52.0` | `MIT` | The Package Authors | [mime-db](https://github.com/jshttp/mime-db#readme) |
| `mime-types` | `2.1.35` | `MIT` | The Package Authors | [mime-types](https://github.com/jshttp/mime-types#readme) |
| `mimic-response` | `3.1.0` | `MIT` | Sindre Sorhus | [mimic-response](https://github.com/sindresorhus/mimic-response#readme) |
| `minimatch` | `10.2.6` | `BlueOak-1.0.0` | Isaac Z. Schlueter | [minimatch](https://github.com/isaacs/minimatch#readme) |
| `minimist` | `1.2.8` | `MIT` | James Halliday | [minimist](https://github.com/minimistjs/minimist) |
| `minipass` | `7.1.3` | `BlueOak-1.0.0` | Isaac Z. Schlueter | [minipass](https://github.com/isaacs/minipass#readme) |
| `mkdirp-classic` | `0.5.3` | `MIT` | Mathias Buus | [mkdirp-classic](https://github.com/mafintosh/mkdirp-classic) |
| `ms` | `2.1.3` | `MIT` | The Package Authors | [ms](https://github.com/vercel/ms#readme) |
| `mute-stream` | `0.0.8` | `ISC` | GitHub Inc. | [mute-stream](https://github.com/npm/mute-stream#readme) |
| `napi-build-utils` | `2.0.0` | `MIT` | Jim Schlight | [napi-build-utils](https://github.com/inspiredware/napi-build-utils#readme) |
| `node-abi` | `3.101.0` | `MIT` | Lukas Geiger | [node-abi](https://github.com/electron/node-abi#readme) |
| `node-addon-api` | `4.3.0` | `MIT` | The Package Authors | [node-addon-api](https://github.com/nodejs/node-addon-api) |
| `node-sarif-builder` | `3.4.0` | `MIT` | Nicolas Vuillamy | [node-sarif-builder](https://github.com/nvuillam/node-sarif-builder#readme) |
| `normalize-package-data` | `6.0.2` | `BSD-2-Clause` | GitHub Inc. | [normalize-package-data](https://github.com/npm/normalize-package-data#readme) |
| `nth-check` | `2.1.1` | `BSD-2-Clause` | Felix Boehm | [nth-check](https://github.com/fb55/nth-check) |
| `object-inspect` | `1.13.4` | `MIT` | James Halliday | [object-inspect](https://github.com/inspect-js/object-inspect) |
| `object-keys` | `1.1.1` | `MIT` | Jordan Harband | [object-keys](https://github.com/ljharb/object-keys#readme) |
| `once` | `1.4.0` | `ISC` | Isaac Z. Schlueter | [once](https://github.com/isaacs/once#readme) |
| `open` | `11.0.4` | `MIT` | Sindre Sorhus | [open](https://github.com/sindresorhus/open#readme) |
| `ovsx` | `1.4.0` | `EPL-2.0` | The Package Authors | [ovsx](https://open-vsx.org) |
| `p-map` | `7.1.1` | `MIT` | Sindre Sorhus | [p-map](https://github.com/sindresorhus/p-map#readme) |
| `parse-json` | `8.3.0` | `MIT` | Sindre Sorhus | [parse-json](https://github.com/sindresorhus/parse-json#readme) |
| `parse-semver` | `1.1.1` | `MIT` | Charlike Mike Reagent | [parse-semver](https://github.com/tunnckoCore/parse-semver#readme) |
| `parse5` | `7.3.0` | `MIT` | Ivan Nikulin | [parse5](https://parse5.js.org) |
| `parse5-htmlparser2-tree-adapter` | `7.1.0` | `MIT` | Ivan Nikulin | [parse5-htmlparser2-tree-adapter](https://parse5.js.org) |
| `parse5-parser-stream` | `7.1.2` | `MIT` | Ivan Nikulin | [parse5-parser-stream](https://github.com/inikulin/parse5) |
| `path-scurry` | `2.0.2` | `BlueOak-1.0.0` | Isaac Z. Schlueter | [path-scurry](https://github.com/isaacs/path-scurry#readme) |
| `path-type` | `6.0.0` | `MIT` | Sindre Sorhus | [path-type](https://github.com/sindresorhus/path-type#readme) |
| `pend` | `1.2.0` | `MIT` | Andrew Kelley | [pend](https://github.com/andrewrk/node-pend#readme) |
| `picocolors` | `1.1.1` | `ISC` | Alexey Raspopov | [picocolors](https://github.com/alexeyraspopov/picocolors#readme) |
| `picomatch` | `2.3.2` | `MIT` | Jon Schlinkert | [picomatch](https://github.com/micromatch/picomatch) |
| `pluralize` | `2.0.0` | `MIT` | Blake Embrey | [pluralize](https://github.com/blakeembrey/pluralize#readme) |
| `powershell-utils` | `0.2.1` | `MIT` | Sindre Sorhus | [powershell-utils](https://github.com/sindresorhus/powershell-utils#readme) |
| `prebuild-install` | `7.1.3` | `MIT` | Mathias Buus | [prebuild-install](https://github.com/prebuild/prebuild-install) |
| `proper-lockfile` | `4.1.2` | `MIT` | André Cruz | [proper-lockfile](https://github.com/moxystudio/node-proper-lockfile) |
| `proxy-agent-negotiate` | `1.1.0` | `MIT` | Nathan Rajlich | [proxy-agent-negotiate](https://github.com/TooTallNate/proxy-agents#readme) |
| `pump` | `3.0.4` | `MIT` | Mathias Buus Madsen | [pump](https://github.com/mafintosh/pump#readme) |
| `punycode.js` | `2.3.1` | `MIT` | Mathias Bynens | [punycode.js](https://mths.be/punycode) |
| `qs` | `6.17.1` | `BSD-3-Clause` | The Package Authors | [qs](https://github.com/ljharb/qs) |
| `queue-microtask` | `1.2.3` | `MIT` | Feross Aboukhadijeh | [queue-microtask](https://github.com/feross/queue-microtask) |
| `rc` | `1.2.8` | `(BSD-2-Clause OR MIT OR Apache-2.0)` | Dominic Tarr | [rc](https://github.com/dominictarr/rc#readme) |
| `rc-config-loader` | `4.1.4` | `MIT` | azu | [rc-config-loader](https://github.com/azu/rc-config-loader) |
| `read` | `1.0.7` | `ISC` | Isaac Z. Schlueter | [read](https://github.com/isaacs/read#readme) |
| `read-pkg` | `9.0.1` | `MIT` | Sindre Sorhus | [read-pkg](https://github.com/sindresorhus/read-pkg#readme) |
| `readable-stream` | `3.6.2` | `MIT` | The Package Authors | [readable-stream](https://github.com/nodejs/readable-stream#readme) |
| `require-from-string` | `2.0.2` | `MIT` | Vsevolod Strukchinsky | [require-from-string](https://github.com/floatdrop/require-from-string#readme) |
| `retry` | `0.12.0` | `MIT` | Tim Koschützki | [retry](https://github.com/tim-kos/node-retry) |
| `reusify` | `1.1.0` | `MIT` | Matteo Collina | [reusify](https://github.com/mcollina/reusify#readme) |
| `run-applescript` | `7.1.0` | `MIT` | Sindre Sorhus | [run-applescript](https://github.com/sindresorhus/run-applescript#readme) |
| `run-parallel` | `1.2.0` | `MIT` | Feross Aboukhadijeh | [run-parallel](https://github.com/feross/run-parallel) |
| `safe-buffer` | `5.2.1` | `MIT` | Feross Aboukhadijeh | [safe-buffer](https://github.com/feross/safe-buffer) |
| `safer-buffer` | `2.1.2` | `MIT` | Nikita Skovoroda | [safer-buffer](https://github.com/ChALkeR/safer-buffer#readme) |
| `sax` | `1.6.1` | `BlueOak-1.0.0` | Isaac Z. Schlueter | [sax](https://github.com/isaacs/sax-js#readme) |
| `secretlint` | `10.2.2` | `MIT` | azu | [secretlint](https://github.com/secretlint/secretlint/tree/master/packages/secretlint/) |
| `semver` | `5.7.3` | `ISC` | GitHub Inc. | [semver](https://github.com/npm/node-semver#readme) |
| `side-channel` | `1.1.1` | `MIT` | Jordan Harband | [side-channel](https://github.com/ljharb/side-channel#readme) |
| `side-channel-list` | `1.0.1` | `MIT` | Jordan Harband | [side-channel-list](https://github.com/ljharb/side-channel-list#readme) |
| `side-channel-map` | `1.0.1` | `MIT` | Jordan Harband | [side-channel-map](https://github.com/ljharb/side-channel-map#readme) |
| `side-channel-weakmap` | `1.0.2` | `MIT` | Jordan Harband | [side-channel-weakmap](https://github.com/ljharb/side-channel-weakmap#readme) |
| `signal-exit` | `3.0.7` | `ISC` | Ben Coe | [signal-exit](https://github.com/tapjs/signal-exit#readme) |
| `simple-concat` | `1.0.1` | `MIT` | Feross Aboukhadijeh | [simple-concat](https://github.com/feross/simple-concat) |
| `simple-get` | `4.0.1` | `MIT` | Feross Aboukhadijeh | [simple-get](https://github.com/feross/simple-get) |
| `simple-invariant` | `2.0.1` | `MIT` | Overlook Motel | [simple-invariant](https://github.com/overlookmotel/simple-invariant#readme) |
| `slash` | `5.1.0` | `MIT` | Sindre Sorhus | [slash](https://github.com/sindresorhus/slash#readme) |
| `slice-ansi` | `4.0.0` | `MIT` | The Package Authors | [slice-ansi](https://github.com/chalk/slice-ansi#readme) |
| `spdx-correct` | `3.2.0` | `Apache-2.0` | The Package Authors | [spdx-correct](https://github.com/jslicense/spdx-correct.js#readme) |
| `spdx-exceptions` | `2.5.0` | `CC-BY-3.0` | The Linux Foundation | [spdx-exceptions](https://github.com/kemitchell/spdx-exceptions.json#readme) |
| `spdx-expression-parse` | `3.0.1` | `MIT` | Kyle E. Mitchell | [spdx-expression-parse](https://github.com/jslicense/spdx-expression-parse.js#readme) |
| `spdx-license-ids` | `3.0.24` | `CC0-1.0` | Shinnosuke Watanabe | [spdx-license-ids](https://github.com/jslicense/spdx-license-ids#readme) |
| `string-width` | `4.2.3` | `MIT` | Sindre Sorhus | [string-width](https://github.com/sindresorhus/string-width#readme) |
| `string_decoder` | `1.3.0` | `MIT` | The Package Authors | [string_decoder](https://github.com/nodejs/string_decoder) |
| `strip-ansi` | `6.0.1` | `MIT` | Sindre Sorhus | [strip-ansi](https://github.com/chalk/strip-ansi#readme) |
| `strip-json-comments` | `2.0.1` | `MIT` | Sindre Sorhus | [strip-json-comments](https://github.com/sindresorhus/strip-json-comments#readme) |
| `structured-source` | `4.0.0` | `BSD-2-Clause` | Yusuke SUZUKI | [structured-source](https://github.com/textlint/structured-source) |
| `supports-color` | `7.2.0` | `MIT` | Sindre Sorhus | [supports-color](https://github.com/chalk/supports-color#readme) |
| `supports-hyperlinks` | `3.2.0` | `MIT` | The Package Authors | [supports-hyperlinks](https://github.com/chalk/supports-hyperlinks#readme) |
| `table` | `6.10.1` | `BSD-3-Clause` | Gajus Kuizinas | [table](https://github.com/gajus/table#readme) |
| `tar-fs` | `2.1.5` | `MIT` | Mathias Buus | [tar-fs](https://github.com/mafintosh/tar-fs) |
| `tar-stream` | `2.2.0` | `MIT` | Mathias Buus | [tar-stream](https://github.com/mafintosh/tar-stream) |
| `terminal-link` | `4.0.0` | `MIT` | Sindre Sorhus | [terminal-link](https://github.com/sindresorhus/terminal-link#readme) |
| `text-table` | `0.2.0` | `MIT` | James Halliday | [text-table](https://github.com/substack/text-table) |
| `textextensions` | `6.11.0` | `Artistic-2.0` | Benjamin Lupton | [textextensions](https://github.com/bevry/textextensions) |
| `tinyglobby` | `0.2.17` | `MIT` | Superchupu | [tinyglobby](https://superchupu.dev/tinyglobby) |
| `tmp` | `0.2.7` | `MIT` | KARASZI István | [tmp](http://github.com/raszi/node-tmp) |
| `to-regex-range` | `5.0.1` | `MIT` | Jon Schlinkert | [to-regex-range](https://github.com/micromatch/to-regex-range) |
| `tslib` | `2.9.1` | `0BSD` | Microsoft Corp. | [tslib](https://www.typescriptlang.org/) |
| `tsx` | `4.23.15` | `MIT` | Hiroki Osame | [tsx](https://tsx.hirok.io) |
| `tunnel` | `0.0.6` | `MIT` | Koichi Kobayashi | [tunnel](https://github.com/koichik/node-tunnel/) |
| `tunnel-agent` | `0.6.0` | `Apache-2.0` | Mikeal Rogers | [tunnel-agent](https://github.com/mikeal/tunnel-agent#readme) |
| `type-fest` | `4.41.0` | `(MIT OR CC0-1.0)` | Sindre Sorhus | [type-fest](https://github.com/sindresorhus/type-fest#readme) |
| `typed-rest-client` | `1.8.11` | `MIT` | Microsoft Corporation | [typed-rest-client](https://github.com/Microsoft/typed-rest-client#readme) |
| `typescript` | `5.9.3` | `Apache-2.0` | Microsoft Corp. | [typescript](https://www.typescriptlang.org/) |
| `uc.micro` | `2.1.0` | `MIT` | The Package Authors | [uc.micro](https://github.com/markdown-it/uc.micro#readme) |
| `underscore` | `1.13.8` | `MIT` | Jeremy Ashkenas | [underscore](https://underscorejs.org) |
| `undici` | `7.30.2` | `MIT` | The Package Authors | [undici](https://undici.nodejs.org) |
| `undici-types` | `6.21.0` | `MIT` | The Package Authors | [undici-types](https://undici.nodejs.org) |
| `unicorn-magic` | `0.1.0` | `MIT` | Sindre Sorhus | [unicorn-magic](https://github.com/sindresorhus/unicorn-magic#readme) |
| `universalify` | `2.0.1` | `MIT` | Ryan Zimmerman | [universalify](https://github.com/RyanZim/universalify#readme) |
| `url-join` | `4.0.1` | `MIT` | José F. Romaniello | [url-join](https://github.com/jfromaniello/url-join#readme) |
| `util-deprecate` | `1.0.2` | `MIT` | Nathan Rajlich | [util-deprecate](https://github.com/TooTallNate/util-deprecate) |
| `validate-npm-package-license` | `3.0.4` | `Apache-2.0` | Kyle E. Mitchell | [validate-npm-package-license](https://github.com/kemitchell/validate-npm-package-license.js#readme) |
| `version-range` | `4.15.0` | `Artistic-2.0` | Benjamin Lupton | [version-range](https://github.com/bevry/version-range) |
| `whatwg-encoding` | `3.1.1` | `MIT` | Domenic Denicola | [whatwg-encoding](https://github.com/jsdom/whatwg-encoding#readme) |
| `whatwg-mimetype` | `4.0.0` | `MIT` | Domenic Denicola | [whatwg-mimetype](https://github.com/jsdom/whatwg-mimetype#readme) |
| `wrap-ansi` | `6.2.0` | `MIT` | Sindre Sorhus | [wrap-ansi](https://github.com/chalk/wrap-ansi#readme) |
| `wrappy` | `1.0.2` | `ISC` | Isaac Z. Schlueter | [wrappy](https://github.com/npm/wrappy) |
| `ws` | `8.22.2` | `MIT` | Einar Otto Stangvik | [ws](https://github.com/websockets/ws) |
| `wsl-utils` | `1.0.1` | `MIT` | Sindre Sorhus | [wsl-utils](https://github.com/sindresorhus/wsl-utils#readme) |
| `xml2js` | `0.5.0` | `MIT` | Marek Kubica | [xml2js](https://github.com/Leonidas-from-XIV/node-xml2js) |
| `xmlbuilder` | `11.0.1` | `MIT` | Ozgur Ozcitak | [xmlbuilder](http://github.com/oozcitak/xmlbuilder-js) |
| `yallist` | `4.0.0` | `ISC` | Isaac Z. Schlueter | [yallist](https://github.com/isaacs/yallist#readme) |
| `yauzl` | `3.4.0` | `MIT` | Josh Wolfe | [yauzl](https://github.com/thejoshwolfe/yauzl) |
| `yauzl-promise` | `4.0.0` | `MIT` | Overlook Motel | [yauzl-promise](https://github.com/overlookmotel/yauzl-promise#readme) |
| `yazl` | `2.5.1` | `MIT` | Josh Wolfe | [yazl](https://github.com/thejoshwolfe/yazl) |
| `yoctocolors-cjs` | `2.1.3` | `MIT` | Sindre Sorhus | [yoctocolors-cjs](https://github.com/sindresorhus/yoctocolors#readme) |

---

## 4. Product Landing Page Dependencies

The following 346 packages are utilized within the WebGPU product landing page (`landing-page/`):

| Package | Version | SPDX License | Author / Maintainer | Project Link |
| :--- | :--- | :--- | :--- | :--- |
| `@astrojs/compiler` | `2.13.1` | `MIT` | withastro | [@astrojs/compiler](https://astro.build) |
| `@astrojs/internal-helpers` | `0.6.0` | `MIT` | withastro | [@astrojs/internal-helpers](https://github.com/withastro/astro#readme) |
| `@astrojs/markdown-remark` | `6.2.0` | `MIT` | withastro | [@astrojs/markdown-remark](https://astro.build) |
| `@astrojs/prism` | `3.2.0` | `MIT` | withastro | [@astrojs/prism](https://docs.astro.build/en/reference/api-reference/#prism-) |
| `@astrojs/react` | `4.4.0` | `MIT` | withastro | [@astrojs/react](https://docs.astro.build/en/guides/integrations-guide/react/) |
| `@astrojs/tailwind` | `6.0.2` | `MIT` | withastro | [@astrojs/tailwind](https://docs.astro.build/en/guides/integrations-guide/tailwind/) |
| `@astrojs/telemetry` | `3.2.0` | `MIT` | withastro | [@astrojs/telemetry](https://astro.build) |
| `@babel/code-frame` | `7.29.7` | `MIT` | The Babel Team | [@babel/code-frame](https://babel.dev/docs/en/next/babel-code-frame) |
| `@babel/compat-data` | `7.29.7` | `MIT` | The Babel Team | [@babel/compat-data](https://github.com/babel/babel#readme) |
| `@babel/core` | `7.29.7` | `MIT` | The Babel Team | [@babel/core](https://babel.dev/docs/en/next/babel-core) |
| `@babel/generator` | `7.29.12` | `MIT` | The Babel Team | [@babel/generator](https://babel.dev/docs/en/next/babel-generator) |
| `@babel/helper-compilation-targets` | `7.29.7` | `MIT` | The Babel Team | [@babel/helper-compilation-targets](https://github.com/babel/babel#readme) |
| `@babel/helper-globals` | `7.29.7` | `MIT` | The Babel Team | [@babel/helper-globals](https://github.com/babel/babel#readme) |
| `@babel/helper-module-imports` | `7.29.7` | `MIT` | The Babel Team | [@babel/helper-module-imports](https://babel.dev/docs/en/next/babel-helper-module-imports) |
| `@babel/helper-module-transforms` | `7.29.7` | `MIT` | The Babel Team | [@babel/helper-module-transforms](https://babel.dev/docs/en/next/babel-helper-module-transforms) |
| `@babel/helper-plugin-utils` | `7.29.7` | `MIT` | The Babel Team | [@babel/helper-plugin-utils](https://babel.dev/docs/en/next/babel-helper-plugin-utils) |
| `@babel/helper-string-parser` | `7.29.11` | `MIT` | The Babel Team | [@babel/helper-string-parser](https://babel.dev/docs/en/next/babel-helper-string-parser) |
| `@babel/helper-validator-identifier` | `7.29.7` | `MIT` | The Babel Team | [@babel/helper-validator-identifier](https://github.com/babel/babel#readme) |
| `@babel/helper-validator-option` | `7.29.7` | `MIT` | The Babel Team | [@babel/helper-validator-option](https://github.com/babel/babel#readme) |
| `@babel/helpers` | `7.29.10` | `MIT` | The Babel Team | [@babel/helpers](https://babel.dev/docs/en/next/babel-helpers) |
| `@babel/parser` | `7.29.12` | `MIT` | The Babel Team | [@babel/parser](https://babel.dev/docs/en/next/babel-parser) |
| `@babel/plugin-transform-react-jsx-self` | `7.29.7` | `MIT` | The Babel Team | [@babel/plugin-transform-react-jsx-self](https://babel.dev/docs/en/next/babel-plugin-transform-react-jsx-self) |
| `@babel/plugin-transform-react-jsx-source` | `7.29.7` | `MIT` | The Babel Team | [@babel/plugin-transform-react-jsx-source](https://babel.dev/docs/en/next/babel-plugin-transform-react-jsx-source) |
| `@babel/template` | `7.29.7` | `MIT` | The Babel Team | [@babel/template](https://babel.dev/docs/en/next/babel-template) |
| `@babel/traverse` | `7.29.12` | `MIT` | The Babel Team | [@babel/traverse](https://babel.dev/docs/en/next/babel-traverse) |
| `@babel/types` | `7.29.11` | `MIT` | The Babel Team | [@babel/types](https://babel.dev/docs/en/next/babel-types) |
| `@dimforge/rapier3d-compat` | `0.12.0` | `Apache-2.0` | The Package Authors | [@dimforge/rapier3d-compat](https://rapier.rs) |
| `@esbuild/win32-arm64` | `0.25.12` | `MIT` | The Package Authors | [@esbuild/win32-arm64](https://github.com/evanw/esbuild#readme) |
| `@jridgewell/gen-mapping` | `0.3.13` | `MIT` | Justin Ridgewell | [@jridgewell/gen-mapping](https://github.com/jridgewell/sourcemaps/tree/main/packages/gen-mapping) |
| `@jridgewell/remapping` | `2.3.5` | `MIT` | Justin Ridgewell | [@jridgewell/remapping](https://github.com/jridgewell/sourcemaps/tree/main/packages/remapping) |
| `@jridgewell/resolve-uri` | `3.1.2` | `MIT` | Justin Ridgewell | [@jridgewell/resolve-uri](https://github.com/jridgewell/resolve-uri#readme) |
| `@jridgewell/sourcemap-codec` | `1.6.0` | `MIT` | Justin Ridgewell | [@jridgewell/sourcemap-codec](https://github.com/jridgewell/sourcemaps/tree/main/packages/sourcemap-codec) |
| `@jridgewell/trace-mapping` | `0.3.31` | `MIT` | Justin Ridgewell | [@jridgewell/trace-mapping](https://github.com/jridgewell/sourcemaps/tree/main/packages/trace-mapping) |
| `@oslojs/encoding` | `1.1.0` | `MIT` | pilcrowOnPaper | [@oslojs/encoding](https://github.com/oslo-project/encoding#readme) |
| `@rolldown/pluginutils` | `1.0.0-beta.27` | `MIT` | The Package Authors | [@rolldown/pluginutils](https://github.com/rolldown/rolldown#readme) |
| `@rollup/pluginutils` | `5.5.1` | `MIT` | Rich Harris | [@rollup/pluginutils](https://github.com/rollup/plugins/tree/master/packages/pluginutils#readme) |
| `@rollup/rollup-win32-arm64-msvc` | `4.67.4` | `MIT` | Lukas Taegert-Atkinson | [@rollup/rollup-win32-arm64-msvc](https://rollupjs.org/) |
| `@shikijs/core` | `1.29.2` | `MIT` | Pine Wu | [@shikijs/core](https://github.com/shikijs/shiki#readme) |
| `@shikijs/engine-javascript` | `1.29.2` | `MIT` | Anthony Fu | [@shikijs/engine-javascript](https://github.com/shikijs/shiki#readme) |
| `@shikijs/engine-oniguruma` | `1.29.2` | `MIT` | Anthony Fu | [@shikijs/engine-oniguruma](https://github.com/shikijs/shiki#readme) |
| `@shikijs/langs` | `1.29.2` | `MIT` | Anthony Fu | [@shikijs/langs](https://github.com/shikijs/shiki#readme) |
| `@shikijs/primitive` | `4.5.0` | `MIT` | Anthony Fu | [@shikijs/primitive](https://github.com/shikijs/shiki#readme) |
| `@shikijs/themes` | `1.29.2` | `MIT` | Anthony Fu | [@shikijs/themes](https://github.com/shikijs/shiki#readme) |
| `@shikijs/types` | `1.29.2` | `MIT` | Anthony Fu | [@shikijs/types](https://github.com/shikijs/shiki#readme) |
| `@shikijs/vscode-textmate` | `10.1.0` | `MIT` | Microsoft Corporation | [@shikijs/vscode-textmate](https://github.com/shikijs/vscode-textmate#readme) |
| `@tailwindcss/node` | `4.3.3` | `MIT` | The Package Authors | [@tailwindcss/node](https://tailwindcss.com) |
| `@tailwindcss/oxide` | `4.3.3` | `MIT` | The Package Authors | [@tailwindcss/oxide](https://github.com/tailwindlabs/tailwindcss#readme) |
| `@tailwindcss/oxide-win32-arm64-msvc` | `4.3.3` | `MIT` | The Package Authors | [@tailwindcss/oxide-win32-arm64-msvc](https://github.com/tailwindlabs/tailwindcss#readme) |
| `@tailwindcss/vite` | `4.3.3` | `MIT` | The Package Authors | [@tailwindcss/vite](https://tailwindcss.com) |
| `@tweenjs/tween.js` | `23.1.3` | `MIT` | tween.js contributors | [@tweenjs/tween.js](https://github.com/tweenjs/tween.js) |
| `@types/babel__core` | `7.20.5` | `MIT` | The Package Authors | [@types/babel__core](https://github.com/DefinitelyTyped/DefinitelyTyped/tree/master/types/babel__core) |
| `@types/babel__generator` | `7.27.0` | `MIT` | The Package Authors | [@types/babel__generator](https://github.com/DefinitelyTyped/DefinitelyTyped/tree/master/types/babel__generator) |
| `@types/babel__template` | `7.4.4` | `MIT` | The Package Authors | [@types/babel__template](https://github.com/DefinitelyTyped/DefinitelyTyped/tree/master/types/babel__template) |
| `@types/babel__traverse` | `7.28.0` | `MIT` | The Package Authors | [@types/babel__traverse](https://github.com/DefinitelyTyped/DefinitelyTyped/tree/master/types/babel__traverse) |
| `@types/cookie` | `0.6.0` | `MIT` | The Package Authors | [@types/cookie](https://github.com/DefinitelyTyped/DefinitelyTyped/tree/master/types/cookie) |
| `@types/debug` | `4.1.13` | `MIT` | The Package Authors | [@types/debug](https://github.com/DefinitelyTyped/DefinitelyTyped/tree/master/types/debug) |
| `@types/estree` | `1.0.10` | `MIT` | The Package Authors | [@types/estree](https://github.com/DefinitelyTyped/DefinitelyTyped/tree/master/types/estree) |
| `@types/hast` | `3.0.5` | `MIT` | The Package Authors | [@types/hast](https://github.com/DefinitelyTyped/DefinitelyTyped/tree/master/types/hast) |
| `@types/mdast` | `4.0.4` | `MIT` | The Package Authors | [@types/mdast](https://github.com/DefinitelyTyped/DefinitelyTyped/tree/master/types/mdast) |
| `@types/ms` | `2.1.0` | `MIT` | The Package Authors | [@types/ms](https://github.com/DefinitelyTyped/DefinitelyTyped/tree/master/types/ms) |
| `@types/nlcst` | `2.0.3` | `MIT` | The Package Authors | [@types/nlcst](https://github.com/DefinitelyTyped/DefinitelyTyped/tree/master/types/nlcst) |
| `@types/react` | `19.3.0` | `MIT` | The Package Authors | [@types/react](https://github.com/DefinitelyTyped/DefinitelyTyped/tree/master/types/react) |
| `@types/react-dom` | `19.3.0` | `MIT` | The Package Authors | [@types/react-dom](https://github.com/DefinitelyTyped/DefinitelyTyped/tree/master/types/react-dom) |
| `@types/stats.js` | `0.17.4` | `MIT` | The Package Authors | [@types/stats.js](https://github.com/DefinitelyTyped/DefinitelyTyped/tree/master/types/stats.js) |
| `@types/three` | `0.187.0` | `MIT` | The Package Authors | [@types/three](https://github.com/DefinitelyTyped/DefinitelyTyped/tree/master/types/three) |
| `@types/unist` | `3.0.3` | `MIT` | The Package Authors | [@types/unist](https://github.com/DefinitelyTyped/DefinitelyTyped/tree/master/types/unist) |
| `@types/webxr` | `0.5.24` | `MIT` | The Package Authors | [@types/webxr](https://github.com/DefinitelyTyped/DefinitelyTyped/tree/master/types/webxr) |
| `@ungap/structured-clone` | `1.4.0` | `ISC` | Andrea Giammarchi | [@ungap/structured-clone](https://github.com/ungap/structured-clone#readme) |
| `@vitejs/plugin-react` | `4.7.0` | `MIT` | Evan You | [@vitejs/plugin-react](https://github.com/vitejs/vite-plugin-react/tree/main/packages/plugin-react#readme) |
| `acorn` | `8.19.0` | `MIT` | The Package Authors | [acorn](https://github.com/acornjs/acorn) |
| `ansi-align` | `3.0.1` | `ISC` | nexdrew | [ansi-align](https://github.com/nexdrew/ansi-align#readme) |
| `ansi-regex` | `5.0.1` | `MIT` | Sindre Sorhus | [ansi-regex](https://github.com/chalk/ansi-regex#readme) |
| `ansi-styles` | `6.2.3` | `MIT` | Sindre Sorhus | [ansi-styles](https://github.com/chalk/ansi-styles#readme) |
| `anymatch` | `3.1.3` | `ISC` | Elan Shanker | [anymatch](https://github.com/micromatch/anymatch) |
| `argparse` | `1.0.10` | `MIT` | The Package Authors | [argparse](https://github.com/nodeca/argparse#readme) |
| `argparse` | `2.0.1` | `Python-2.0` | The Package Authors | [argparse](https://github.com/nodeca/argparse#readme) |
| `aria-query` | `5.3.2` | `Apache-2.0` | Jesse Beach | [aria-query](https://github.com/A11yance/aria-query#readme) |
| `array-iterate` | `2.0.1` | `MIT` | Titus Wormer | [array-iterate](https://github.com/wooorm/array-iterate#readme) |
| `astro` | `5.4.0` | `MIT` | withastro | [astro](https://astro.build) |
| `autoprefixer` | `10.6.2` | `MIT` | Andrey Sitnik | [autoprefixer](https://github.com/postcss/autoprefixer#readme) |
| `axobject-query` | `4.1.0` | `Apache-2.0` | Jesse Beach | [axobject-query](https://github.com/A11yance/axobject-query#readme) |
| `bail` | `2.0.2` | `MIT` | Titus Wormer | [bail](https://github.com/wooorm/bail#readme) |
| `base-64` | `1.0.0` | `MIT` | Mathias Bynens | [base-64](https://mths.be/base64) |
| `baseline-browser-mapping` | `2.11.34` | `Apache-2.0` | The Package Authors | [baseline-browser-mapping](https://github.com/web-platform-dx/baseline-browser-mapping#readme) |
| `boxen` | `8.0.1` | `MIT` | Sindre Sorhus | [boxen](https://github.com/sindresorhus/boxen#readme) |
| `braces` | `3.0.3` | `MIT` | Jon Schlinkert | [braces](https://github.com/micromatch/braces) |
| `browserslist` | `4.29.5` | `MIT` | Andrey Sitnik | [browserslist](https://github.com/browserslist/browserslist#readme) |
| `camelcase` | `8.0.0` | `MIT` | Sindre Sorhus | [camelcase](https://github.com/sindresorhus/camelcase#readme) |
| `caniuse-lite` | `1.0.30001820` | `CC-BY-4.0` | Ben Briggs | [caniuse-lite](https://github.com/browserslist/caniuse-lite#readme) |
| `ccount` | `2.0.1` | `MIT` | Titus Wormer | [ccount](https://github.com/wooorm/ccount#readme) |
| `chalk` | `5.6.2` | `MIT` | The Package Authors | [chalk](https://github.com/chalk/chalk#readme) |
| `character-entities` | `2.0.2` | `MIT` | Titus Wormer | [character-entities](https://github.com/wooorm/character-entities#readme) |
| `character-entities-html4` | `2.1.0` | `MIT` | Titus Wormer | [character-entities-html4](https://github.com/wooorm/character-entities-html4#readme) |
| `character-entities-legacy` | `3.0.0` | `MIT` | Titus Wormer | [character-entities-legacy](https://github.com/wooorm/character-entities-legacy#readme) |
| `chokidar` | `5.0.0` | `MIT` | Paul Miller | [chokidar](https://github.com/paulmillr/chokidar) |
| `ci-info` | `4.4.0` | `MIT` | Thomas Watson Steen | [ci-info](https://github.com/watson/ci-info) |
| `cli-boxes` | `3.0.0` | `MIT` | Sindre Sorhus | [cli-boxes](https://github.com/sindresorhus/cli-boxes#readme) |
| `clsx` | `2.1.1` | `MIT` | Luke Edwards | [clsx](https://github.com/lukeed/clsx#readme) |
| `color` | `4.2.3` | `MIT` | The Package Authors | [color](https://github.com/Qix-/color#readme) |
| `color-convert` | `2.0.1` | `MIT` | Heather Arthur | [color-convert](https://github.com/Qix-/color-convert#readme) |
| `color-name` | `1.1.4` | `MIT` | DY | [color-name](https://github.com/colorjs/color-name) |
| `color-string` | `1.9.1` | `MIT` | Heather Arthur | [color-string](https://github.com/Qix-/color-string#readme) |
| `comma-separated-tokens` | `2.0.3` | `MIT` | Titus Wormer | [comma-separated-tokens](https://github.com/wooorm/comma-separated-tokens#readme) |
| `common-ancestor-path` | `1.0.1` | `ISC` | Isaac Z. Schlueter | [common-ancestor-path](https://github.com/isaacs/common-ancestor-path#readme) |
| `convert-source-map` | `2.0.0` | `MIT` | Thorsten Lorenz | [convert-source-map](https://github.com/thlorenz/convert-source-map) |
| `cookie` | `0.7.2` | `MIT` | Roman Shtylman | [cookie](https://github.com/jshttp/cookie#readme) |
| `cookie-es` | `1.2.3` | `MIT` | The Package Authors | [cookie-es](https://github.com/unjs/cookie-es#readme) |
| `crossws` | `0.3.5` | `MIT` | The Package Authors | [crossws](https://crossws.h3.dev) |
| `cssesc` | `3.0.0` | `MIT` | Mathias Bynens | [cssesc](https://mths.be/cssesc) |
| `csstype` | `3.2.3` | `MIT` | Fredrik Nicol | [csstype](https://github.com/frenic/csstype#readme) |
| `debug` | `4.4.3` | `MIT` | Josh Junon | [debug](https://github.com/debug-js/debug#readme) |
| `decode-named-character-reference` | `1.3.0` | `MIT` | Titus Wormer | [decode-named-character-reference](https://github.com/wooorm/decode-named-character-reference#readme) |
| `defu` | `6.1.7` | `MIT` | The Package Authors | [defu](https://github.com/unjs/defu#readme) |
| `dequal` | `2.0.3` | `MIT` | Luke Edwards | [dequal](https://github.com/lukeed/dequal#readme) |
| `destr` | `2.0.5` | `MIT` | The Package Authors | [destr](https://github.com/unjs/destr#readme) |
| `detect-libc` | `2.1.2` | `Apache-2.0` | Lovell Fuller | [detect-libc](https://github.com/lovell/detect-libc#readme) |
| `deterministic-object-hash` | `2.0.2` | `MIT` | Zane Bauman | [deterministic-object-hash](https://github.com/zbauman3/Deterministic-Object-Hash#readme) |
| `devalue` | `5.9.4` | `MIT` | The Package Authors | [devalue](https://github.com/sveltejs/devalue#readme) |
| `devlop` | `1.1.0` | `MIT` | Titus Wormer | [devlop](https://github.com/wooorm/devlop#readme) |
| `diff` | `5.2.2` | `BSD-3-Clause` | The Package Authors | [diff](https://github.com/kpdecker/jsdiff#readme) |
| `dlv` | `1.1.3` | `MIT` | Jason Miller | [dlv](https://github.com/developit/dlv#readme) |
| `dset` | `3.1.4` | `MIT` | Luke Edwards | [dset](https://github.com/lukeed/dset#readme) |
| `electron-to-chromium` | `1.5.472` | `ISC` | Kilian Valkhof | [electron-to-chromium](https://github.com/Kilian/electron-to-chromium#readme) |
| `emoji-regex` | `8.0.0` | `MIT` | Mathias Bynens | [emoji-regex](https://mths.be/emoji-regex) |
| `emoji-regex-xs` | `1.0.0` | `MIT` | Steven Levithan | [emoji-regex-xs](https://github.com/slevithan/emoji-regex-xs#readme) |
| `enhanced-resolve` | `5.26.0` | `MIT` | Tobias Koppers @sokra | [enhanced-resolve](https://github.com/webpack/enhanced-resolve#readme) |
| `entities` | `6.0.1` | `BSD-2-Clause` | Felix Boehm | [entities](https://github.com/fb55/entities#readme) |
| `es-module-lexer` | `1.7.0` | `MIT` | Guy Bedford | [es-module-lexer](https://github.com/guybedford/es-module-lexer#readme) |
| `esbuild` | `0.25.12` | `MIT` | The Package Authors | [esbuild](https://github.com/evanw/esbuild#readme) |
| `esbuild-wasm` | `0.28.2` | `MIT` | The Package Authors | [esbuild-wasm](https://github.com/evanw/esbuild#readme) |
| `escalade` | `3.2.0` | `MIT` | Luke Edwards | [escalade](https://github.com/lukeed/escalade#readme) |
| `escape-string-regexp` | `5.0.0` | `MIT` | Sindre Sorhus | [escape-string-regexp](https://github.com/sindresorhus/escape-string-regexp#readme) |
| `esprima` | `4.0.1` | `BSD-2-Clause` | Ariya Hidayat | [esprima](http://esprima.org) |
| `estree-walker` | `2.0.2` | `MIT` | Rich Harris | [estree-walker](https://github.com/Rich-Harris/estree-walker#readme) |
| `eventemitter3` | `5.0.4` | `MIT` | Arnout Kazemier | [eventemitter3](https://github.com/primus/eventemitter3#readme) |
| `extend` | `3.0.2` | `MIT` | Stefan Thomas | [extend](https://github.com/justmoon/node-extend#readme) |
| `fdir` | `6.5.0` | `MIT` | thecodrr | [fdir](https://github.com/thecodrr/fdir#readme) |
| `fflate` | `0.8.3` | `MIT` | Arjun Barrett | [fflate](https://101arrowz.github.io/fflate) |
| `fill-range` | `7.1.1` | `MIT` | Jon Schlinkert | [fill-range](https://github.com/jonschlinkert/fill-range) |
| `find-up` | `4.1.0` | `MIT` | Sindre Sorhus | [find-up](https://github.com/sindresorhus/find-up#readme) |
| `find-up-simple` | `1.0.1` | `MIT` | Sindre Sorhus | [find-up-simple](https://github.com/sindresorhus/find-up-simple#readme) |
| `find-yarn-workspace-root2` | `1.2.16` | `Apache-2.0` | Square, Inc. | [find-yarn-workspace-root2](https://github.com/bluelovers/find-yarn-workspace-root/#readme) |
| `flattie` | `1.1.1` | `MIT` | Luke Edwards | [flattie](https://github.com/lukeed/flattie#readme) |
| `fraction.js` | `5.3.4` | `MIT` | Robert Eisele | [fraction.js](https://raw.org/article/rational-numbers-in-javascript/) |
| `gensync` | `1.0.0-beta.2` | `MIT` | Logan Smyth | [gensync](https://github.com/loganfsmyth/gensync) |
| `get-east-asian-width` | `1.7.0` | `MIT` | Sindre Sorhus | [get-east-asian-width](https://github.com/sindresorhus/get-east-asian-width#readme) |
| `github-slugger` | `2.0.0` | `ISC` | Dan Flettre | [github-slugger](https://github.com/Flet/github-slugger) |
| `graceful-fs` | `4.2.11` | `ISC` | The Package Authors | [graceful-fs](https://github.com/isaacs/node-graceful-fs#readme) |
| `h3` | `1.15.11` | `MIT` | The Package Authors | [h3](https://github.com/h3js/h3#readme) |
| `hast-util-from-html` | `2.0.3` | `MIT` | Titus Wormer | [hast-util-from-html](https://github.com/syntax-tree/hast-util-from-html#readme) |
| `hast-util-from-parse5` | `8.0.4` | `MIT` | Titus Wormer | [hast-util-from-parse5](https://github.com/syntax-tree/hast-util-from-parse5#readme) |
| `hast-util-parse-selector` | `4.0.0` | `MIT` | Titus Wormer | [hast-util-parse-selector](https://github.com/syntax-tree/hast-util-parse-selector#readme) |
| `hast-util-raw` | `9.1.0` | `MIT` | Titus Wormer | [hast-util-raw](https://github.com/syntax-tree/hast-util-raw#readme) |
| `hast-util-to-html` | `9.0.6` | `MIT` | Titus Wormer | [hast-util-to-html](https://github.com/syntax-tree/hast-util-to-html#readme) |
| `hast-util-to-parse5` | `8.0.1` | `MIT` | Titus Wormer | [hast-util-to-parse5](https://github.com/syntax-tree/hast-util-to-parse5#readme) |
| `hast-util-to-text` | `4.0.3` | `MIT` | Titus Wormer | [hast-util-to-text](https://github.com/syntax-tree/hast-util-to-text#readme) |
| `hast-util-whitespace` | `3.0.0` | `MIT` | Titus Wormer | [hast-util-whitespace](https://github.com/syntax-tree/hast-util-whitespace#readme) |
| `hastscript` | `9.0.3` | `MIT` | Titus Wormer | [hastscript](https://github.com/syntax-tree/hastscript#readme) |
| `html-escaper` | `3.0.3` | `MIT` | Andrea Giammarchi | [html-escaper](https://github.com/WebReflection/html-escaper) |
| `html-void-elements` | `3.0.0` | `MIT` | Titus Wormer | [html-void-elements](https://github.com/wooorm/html-void-elements#readme) |
| `http-cache-semantics` | `4.3.0` | `BSD-2-Clause` | Kornel Lesiński | [http-cache-semantics](https://github.com/kornelski/http-cache-semantics#readme) |
| `import-meta-resolve` | `4.2.0` | `MIT` | Titus Wormer | [import-meta-resolve](https://github.com/wooorm/import-meta-resolve#readme) |
| `iron-webcrypto` | `1.2.1` | `MIT` | Divyansh Singh | [iron-webcrypto](https://github.com/brc-dd/iron-webcrypto#readme) |
| `is-arrayish` | `0.3.4` | `MIT` | Qix | [is-arrayish](https://github.com/qix-/node-is-arrayish#readme) |
| `is-docker` | `3.0.0` | `MIT` | Sindre Sorhus | [is-docker](https://github.com/sindresorhus/is-docker#readme) |
| `is-fullwidth-code-point` | `3.0.0` | `MIT` | Sindre Sorhus | [is-fullwidth-code-point](https://github.com/sindresorhus/is-fullwidth-code-point#readme) |
| `is-inside-container` | `1.0.0` | `MIT` | Sindre Sorhus | [is-inside-container](https://github.com/sindresorhus/is-inside-container#readme) |
| `is-number` | `7.0.0` | `MIT` | Jon Schlinkert | [is-number](https://github.com/jonschlinkert/is-number) |
| `is-plain-obj` | `4.1.0` | `MIT` | Sindre Sorhus | [is-plain-obj](https://github.com/sindresorhus/is-plain-obj#readme) |
| `is-wsl` | `3.1.1` | `MIT` | Sindre Sorhus | [is-wsl](https://github.com/sindresorhus/is-wsl#readme) |
| `jiti` | `2.7.0` | `MIT` | The Package Authors | [jiti](https://github.com/unjs/jiti#readme) |
| `js-tokens` | `4.0.0` | `MIT` | Simon Lydell | [js-tokens](https://github.com/lydell/js-tokens#readme) |
| `js-yaml` | `3.15.2` | `MIT` | Vladimir Zapparov | [js-yaml](https://github.com/nodeca/js-yaml#readme) |
| `jsesc` | `3.1.0` | `MIT` | Mathias Bynens | [jsesc](https://mths.be/jsesc) |
| `json5` | `2.2.3` | `MIT` | Aseem Kishore | [json5](http://json5.org/) |
| `kleur` | `3.0.3` | `MIT` | Luke Edwards | [kleur](https://github.com/lukeed/kleur#readme) |
| `lightningcss` | `1.32.0` | `MPL-2.0` | The Package Authors | [lightningcss](https://github.com/parcel-bundler/lightningcss#readme) |
| `lightningcss-win32-arm64-msvc` | `1.32.0` | `MPL-2.0` | The Package Authors | [lightningcss-win32-arm64-msvc](https://github.com/parcel-bundler/lightningcss#readme) |
| `lilconfig` | `3.1.4` | `MIT` | antonk52 | [lilconfig](https://github.com/antonk52/lilconfig#readme) |
| `load-yaml-file` | `0.2.0` | `MIT` | The Package Authors | [load-yaml-file](https://github.com/LinusU/load-yaml-file#readme) |
| `locate-path` | `5.0.0` | `MIT` | Sindre Sorhus | [locate-path](https://github.com/sindresorhus/locate-path#readme) |
| `longest-streak` | `3.1.0` | `MIT` | Titus Wormer | [longest-streak](https://github.com/wooorm/longest-streak#readme) |
| `lru-cache` | `5.1.1` | `ISC` | Isaac Z. Schlueter | [lru-cache](https://github.com/isaacs/node-lru-cache#readme) |
| `lru-cache` | `11.5.3` | `BlueOak-1.0.0` | Isaac Z. Schlueter | [lru-cache](https://github.com/isaacs/node-lru-cache#readme) |
| `lucide-react` | `1.66.0` | `ISC` | Eric Fennis | [lucide-react](https://lucide.dev) |
| `magic-string` | `0.30.21` | `MIT` | Rich Harris | [magic-string](https://github.com/Rich-Harris/magic-string#readme) |
| `magicast` | `0.3.5` | `MIT` | The Package Authors | [magicast](https://github.com/unjs/magicast#readme) |
| `markdown-table` | `3.0.4` | `MIT` | Titus Wormer | [markdown-table](https://github.com/wooorm/markdown-table#readme) |
| `mdast-util-definitions` | `6.0.0` | `MIT` | Titus Wormer | [mdast-util-definitions](https://github.com/syntax-tree/mdast-util-definitions#readme) |
| `mdast-util-find-and-replace` | `3.0.4` | `MIT` | Titus Wormer | [mdast-util-find-and-replace](https://github.com/syntax-tree/mdast-util-find-and-replace#readme) |
| `mdast-util-from-markdown` | `2.1.0` | `MIT` | Titus Wormer | [mdast-util-from-markdown](https://github.com/syntax-tree/mdast-util-from-markdown#readme) |
| `mdast-util-gfm` | `3.1.0` | `MIT` | Titus Wormer | [mdast-util-gfm](https://github.com/syntax-tree/mdast-util-gfm#readme) |
| `mdast-util-gfm-autolink-literal` | `2.0.1` | `MIT` | Titus Wormer | [mdast-util-gfm-autolink-literal](https://github.com/syntax-tree/mdast-util-gfm-autolink-literal#readme) |
| `mdast-util-gfm-footnote` | `2.1.0` | `MIT` | Titus Wormer | [mdast-util-gfm-footnote](https://github.com/syntax-tree/mdast-util-gfm-footnote#readme) |
| `mdast-util-gfm-strikethrough` | `2.0.1` | `MIT` | Titus Wormer | [mdast-util-gfm-strikethrough](https://github.com/syntax-tree/mdast-util-gfm-strikethrough#readme) |
| `mdast-util-gfm-table` | `2.0.0` | `MIT` | Titus Wormer | [mdast-util-gfm-table](https://github.com/syntax-tree/mdast-util-gfm-table#readme) |
| `mdast-util-gfm-task-list-item` | `2.0.0` | `MIT` | Titus Wormer | [mdast-util-gfm-task-list-item](https://github.com/syntax-tree/mdast-util-gfm-task-list-item#readme) |
| `mdast-util-phrasing` | `4.1.0` | `MIT` | Victor Felder | [mdast-util-phrasing](https://github.com/syntax-tree/mdast-util-phrasing#readme) |
| `mdast-util-to-hast` | `13.2.1` | `MIT` | Titus Wormer | [mdast-util-to-hast](https://github.com/syntax-tree/mdast-util-to-hast#readme) |
| `mdast-util-to-markdown` | `2.2.1` | `MIT` | Titus Wormer | [mdast-util-to-markdown](https://github.com/syntax-tree/mdast-util-to-markdown#readme) |
| `mdast-util-to-string` | `4.0.0` | `MIT` | Titus Wormer | [mdast-util-to-string](https://github.com/syntax-tree/mdast-util-to-string#readme) |
| `meshoptimizer` | `1.1.1` | `MIT` | Arseny Kapoulkine | [meshoptimizer](https://github.com/zeux/meshoptimizer) |
| `micromark` | `4.0.3` | `MIT` | Titus Wormer | [micromark](https://github.com/micromark/micromark/tree/main#readme) |
| `micromark-core-commonmark` | `2.0.4` | `MIT` | Titus Wormer | [micromark-core-commonmark](https://github.com/micromark/micromark/tree/main#readme) |
| `micromark-extension-gfm` | `3.0.0` | `MIT` | Titus Wormer | [micromark-extension-gfm](https://github.com/micromark/micromark-extension-gfm#readme) |
| `micromark-extension-gfm-autolink-literal` | `2.1.0` | `MIT` | Titus Wormer | [micromark-extension-gfm-autolink-literal](https://github.com/micromark/micromark-extension-gfm-autolink-literal#readme) |
| `micromark-extension-gfm-footnote` | `2.1.0` | `MIT` | Titus Wormer | [micromark-extension-gfm-footnote](https://github.com/micromark/micromark-extension-gfm-footnote#readme) |
| `micromark-extension-gfm-strikethrough` | `2.1.0` | `MIT` | Titus Wormer | [micromark-extension-gfm-strikethrough](https://github.com/micromark/micromark-extension-gfm-strikethrough#readme) |
| `micromark-extension-gfm-table` | `2.1.2` | `MIT` | Titus Wormer | [micromark-extension-gfm-table](https://github.com/micromark/micromark-extension-gfm-table#readme) |
| `micromark-extension-gfm-tagfilter` | `2.0.0` | `MIT` | Titus Wormer | [micromark-extension-gfm-tagfilter](https://github.com/micromark/micromark-extension-gfm-tagfilter#readme) |
| `micromark-extension-gfm-task-list-item` | `2.1.0` | `MIT` | Titus Wormer | [micromark-extension-gfm-task-list-item](https://github.com/micromark/micromark-extension-gfm-task-list-item#readme) |
| `micromark-factory-destination` | `2.0.1` | `MIT` | Titus Wormer | [micromark-factory-destination](https://github.com/micromark/micromark/tree/main#readme) |
| `micromark-factory-label` | `2.0.1` | `MIT` | Titus Wormer | [micromark-factory-label](https://github.com/micromark/micromark/tree/main#readme) |
| `micromark-factory-space` | `2.1.0` | `MIT` | Titus Wormer | [micromark-factory-space](https://github.com/micromark/micromark/tree/main#readme) |
| `micromark-factory-title` | `2.0.1` | `MIT` | Titus Wormer | [micromark-factory-title](https://github.com/micromark/micromark/tree/main#readme) |
| `micromark-factory-whitespace` | `2.0.1` | `MIT` | Titus Wormer | [micromark-factory-whitespace](https://github.com/micromark/micromark/tree/main#readme) |
| `micromark-util-character` | `2.1.1` | `MIT` | Titus Wormer | [micromark-util-character](https://github.com/micromark/micromark/tree/main#readme) |
| `micromark-util-chunked` | `2.0.1` | `MIT` | Titus Wormer | [micromark-util-chunked](https://github.com/micromark/micromark/tree/main#readme) |
| `micromark-util-classify-character` | `2.0.1` | `MIT` | Titus Wormer | [micromark-util-classify-character](https://github.com/micromark/micromark/tree/main#readme) |
| `micromark-util-combine-extensions` | `2.0.1` | `MIT` | Titus Wormer | [micromark-util-combine-extensions](https://github.com/micromark/micromark/tree/main#readme) |
| `micromark-util-decode-numeric-character-reference` | `2.0.2` | `MIT` | Titus Wormer | [micromark-util-decode-numeric-character-reference](https://github.com/micromark/micromark/tree/main#readme) |
| `micromark-util-decode-string` | `2.0.1` | `MIT` | Titus Wormer | [micromark-util-decode-string](https://github.com/micromark/micromark/tree/main#readme) |
| `micromark-util-edit-map` | `1.0.0` | `MIT` | Titus Wormer | [micromark-util-edit-map](https://github.com/micromark/micromark/tree/main#readme) |
| `micromark-util-encode` | `2.0.1` | `MIT` | Titus Wormer | [micromark-util-encode](https://github.com/micromark/micromark/tree/main#readme) |
| `micromark-util-html-tag-name` | `2.0.1` | `MIT` | Titus Wormer | [micromark-util-html-tag-name](https://github.com/micromark/micromark/tree/main#readme) |
| `micromark-util-normalize-identifier` | `2.0.1` | `MIT` | Titus Wormer | [micromark-util-normalize-identifier](https://github.com/micromark/micromark/tree/main#readme) |
| `micromark-util-resolve-all` | `2.0.1` | `MIT` | Titus Wormer | [micromark-util-resolve-all](https://github.com/micromark/micromark/tree/main#readme) |
| `micromark-util-sanitize-uri` | `2.0.1` | `MIT` | Titus Wormer | [micromark-util-sanitize-uri](https://github.com/micromark/micromark/tree/main#readme) |
| `micromark-util-subtokenize` | `2.1.0` | `MIT` | Titus Wormer | [micromark-util-subtokenize](https://github.com/micromark/micromark/tree/main#readme) |
| `micromark-util-symbol` | `2.0.1` | `MIT` | Titus Wormer | [micromark-util-symbol](https://github.com/micromark/micromark/tree/main#readme) |
| `micromark-util-types` | `2.0.3` | `MIT` | Titus Wormer | [micromark-util-types](https://github.com/micromark/micromark/tree/main#readme) |
| `micromatch` | `4.0.8` | `MIT` | Jon Schlinkert | [micromatch](https://github.com/micromatch/micromatch) |
| `mrmime` | `2.0.1` | `MIT` | Luke Edwards | [mrmime](https://github.com/lukeed/mrmime#readme) |
| `ms` | `2.1.3` | `MIT` | The Package Authors | [ms](https://github.com/vercel/ms#readme) |
| `nanoid` | `3.3.20` | `MIT` | Andrey Sitnik | [nanoid](https://github.com/ai/nanoid#readme) |
| `neotraverse` | `0.6.18` | `MIT` | Puru Vijay, James Halliday | [neotraverse](https://github.com/PuruVJ/neotraverse) |
| `nlcst-to-string` | `4.0.0` | `MIT` | Titus Wormer | [nlcst-to-string](https://github.com/syntax-tree/nlcst-to-string#readme) |
| `node-fetch-native` | `1.6.7` | `MIT` | The Package Authors | [node-fetch-native](https://github.com/unjs/node-fetch-native#readme) |
| `node-mock-http` | `1.0.5` | `MIT` | The Package Authors | [node-mock-http](https://github.com/unjs/node-mock-http#readme) |
| `node-releases` | `2.0.63` | `MIT` | Sergey Rubanov | [node-releases](https://github.com/chicoxyzzy/node-releases#readme) |
| `normalize-path` | `3.0.0` | `MIT` | Jon Schlinkert | [normalize-path](https://github.com/jonschlinkert/normalize-path) |
| `ofetch` | `1.5.1` | `MIT` | The Package Authors | [ofetch](https://github.com/unjs/ofetch#readme) |
| `oniguruma-parser` | `0.12.2` | `MIT` | Steven Levithan | [oniguruma-parser](https://github.com/slevithan/oniguruma-parser#readme) |
| `oniguruma-to-es` | `2.3.0` | `MIT` | Steven Levithan | [oniguruma-to-es](https://github.com/slevithan/oniguruma-to-es#readme) |
| `p-limit` | `2.3.0` | `MIT` | Sindre Sorhus | [p-limit](https://github.com/sindresorhus/p-limit#readme) |
| `p-locate` | `4.1.0` | `MIT` | Sindre Sorhus | [p-locate](https://github.com/sindresorhus/p-locate#readme) |
| `p-queue` | `8.1.1` | `MIT` | The Package Authors | [p-queue](https://github.com/sindresorhus/p-queue#readme) |
| `p-timeout` | `6.1.4` | `MIT` | Sindre Sorhus | [p-timeout](https://github.com/sindresorhus/p-timeout#readme) |
| `p-try` | `2.2.0` | `MIT` | Sindre Sorhus | [p-try](https://github.com/sindresorhus/p-try#readme) |
| `parse-latin` | `7.0.0` | `MIT` | Titus Wormer | [parse-latin](https://github.com/wooorm/parse-latin#readme) |
| `parse5` | `7.3.0` | `MIT` | Ivan Nikulin | [parse5](https://parse5.js.org) |
| `path-exists` | `4.0.0` | `MIT` | Sindre Sorhus | [path-exists](https://github.com/sindresorhus/path-exists#readme) |
| `picocolors` | `1.1.1` | `ISC` | Alexey Raspopov | [picocolors](https://github.com/alexeyraspopov/picocolors#readme) |
| `picomatch` | `2.3.2` | `MIT` | Jon Schlinkert | [picomatch](https://github.com/micromatch/picomatch) |
| `pify` | `4.0.1` | `MIT` | Sindre Sorhus | [pify](https://github.com/sindresorhus/pify#readme) |
| `pkg-dir` | `4.2.0` | `MIT` | Sindre Sorhus | [pkg-dir](https://github.com/sindresorhus/pkg-dir#readme) |
| `postcss` | `8.5.32` | `MIT` | Andrey Sitnik | [postcss](https://postcss.org/) |
| `postcss-load-config` | `4.0.2` | `MIT` | Michael Ciniawky | [postcss-load-config](https://github.com/postcss/postcss-load-config#readme) |
| `postcss-value-parser` | `4.2.0` | `MIT` | Bogdan Chadkin | [postcss-value-parser](https://github.com/TrySound/postcss-value-parser) |
| `preferred-pm` | `4.1.1` | `MIT` | Zoltan Kochan | [preferred-pm](https://github.com/zkochan/packages/tree/main#readme) |
| `prismjs` | `1.30.0` | `MIT` | Lea Verou | [prismjs](https://github.com/PrismJS/prism#readme) |
| `prompts` | `2.4.2` | `MIT` | Terkel Gjervig | [prompts](https://github.com/terkelg/prompts#readme) |
| `property-information` | `7.2.0` | `MIT` | Titus Wormer | [property-information](https://github.com/wooorm/property-information#readme) |
| `radix3` | `1.1.2` | `MIT` | The Package Authors | [radix3](https://github.com/unjs/radix3#readme) |
| `react` | `19.3.1` | `MIT` | The Package Authors | [react](https://react.dev/) |
| `react-dom` | `19.3.1` | `MIT` | The Package Authors | [react-dom](https://react.dev/) |
| `react-refresh` | `0.17.0` | `MIT` | The Package Authors | [react-refresh](https://react.dev/) |
| `readdirp` | `5.1.1` | `MIT` | Thorsten Lorenz | [readdirp](https://github.com/paulmillr/readdirp) |
| `regex` | `5.1.1` | `MIT` | Steven Levithan | [regex](https://github.com/slevithan/regex#readme) |
| `regex-recursion` | `5.1.1` | `MIT` | Steven Levithan | [regex-recursion](https://github.com/slevithan/regex-recursion#readme) |
| `regex-utilities` | `2.3.0` | `MIT` | Steven Levithan | [regex-utilities](https://github.com/slevithan/regex-utilities#readme) |
| `rehype` | `13.0.2` | `MIT` | Titus Wormer | [rehype](https://github.com/rehypejs/rehype) |
| `rehype-parse` | `9.0.1` | `MIT` | Titus Wormer | [rehype-parse](https://github.com/rehypejs/rehype) |
| `rehype-raw` | `7.0.0` | `MIT` | Titus Wormer | [rehype-raw](https://github.com/rehypejs/rehype-raw#readme) |
| `rehype-stringify` | `10.0.1` | `MIT` | Titus Wormer | [rehype-stringify](https://github.com/rehypejs/rehype) |
| `remark-gfm` | `4.0.1` | `MIT` | Titus Wormer | [remark-gfm](https://github.com/remarkjs/remark-gfm#readme) |
| `remark-parse` | `11.0.0` | `MIT` | Titus Wormer | [remark-parse](https://remark.js.org) |
| `remark-rehype` | `11.1.2` | `MIT` | Titus Wormer | [remark-rehype](https://github.com/remarkjs/remark-rehype#readme) |
| `remark-smartypants` | `3.0.3` | `MIT` | Matija Marohnić | [remark-smartypants](https://github.com/silvenon/remark-smartypants#readme) |
| `remark-stringify` | `11.0.0` | `MIT` | Titus Wormer | [remark-stringify](https://remark.js.org) |
| `retext` | `9.0.0` | `MIT` | Titus Wormer | [retext](https://github.com/retextjs/retext) |
| `retext-latin` | `4.0.0` | `MIT` | Titus Wormer | [retext-latin](https://github.com/retextjs/retext) |
| `retext-smartypants` | `6.2.0` | `MIT` | Titus Wormer | [retext-smartypants](https://github.com/retextjs/retext-smartypants#readme) |
| `retext-stringify` | `4.0.0` | `MIT` | Titus Wormer | [retext-stringify](https://github.com/retextjs/retext) |
| `rollup` | `4.67.4` | `MIT` | Rich Harris | [rollup](https://rollupjs.org/) |
| `scheduler` | `0.28.0` | `MIT` | The Package Authors | [scheduler](https://react.dev/) |
| `semver` | `6.3.1` | `ISC` | GitHub Inc. | [semver](https://github.com/npm/node-semver#readme) |
| `sharp` | `0.33.5` | `Apache-2.0` | Lovell Fuller | [sharp](https://sharp.pixelplumbing.com) |
| `shiki` | `1.29.2` | `MIT` | Pine Wu | [shiki](https://github.com/shikijs/shiki#readme) |
| `simple-swizzle` | `0.2.4` | `MIT` | Qix | [simple-swizzle](https://github.com/qix-/node-simple-swizzle#readme) |
| `sisteransi` | `1.0.5` | `MIT` | Terkel Gjervig | [sisteransi](https://github.com/terkelg/sisteransi#readme) |
| `smol-toml` | `1.9.1` | `BSD-3-Clause` | Cynthia Rey | [smol-toml](https://github.com/squirrelchat/smol-toml#readme) |
| `source-map-js` | `1.2.2` | `BSD-3-Clause` | Valentin 7rulnik Semirulnik | [source-map-js](https://github.com/7rulnik/source-map-js) |
| `space-separated-tokens` | `2.0.2` | `MIT` | Titus Wormer | [space-separated-tokens](https://github.com/wooorm/space-separated-tokens#readme) |
| `sprintf-js` | `1.0.3` | `BSD-3-Clause` | Alexandru Marasteanu | [sprintf-js](https://github.com/alexei/sprintf.js#readme) |
| `string-width` | `4.2.3` | `MIT` | Sindre Sorhus | [string-width](https://github.com/sindresorhus/string-width#readme) |
| `stringify-entities` | `4.0.4` | `MIT` | Titus Wormer | [stringify-entities](https://github.com/wooorm/stringify-entities#readme) |
| `strip-ansi` | `6.0.1` | `MIT` | Sindre Sorhus | [strip-ansi](https://github.com/chalk/strip-ansi#readme) |
| `strip-bom` | `3.0.0` | `MIT` | Sindre Sorhus | [strip-bom](https://github.com/sindresorhus/strip-bom#readme) |
| `tailwind-merge` | `3.7.0` | `MIT` | Dany Castillo | [tailwind-merge](https://github.com/dcastil/tailwind-merge) |
| `tailwindcss` | `4.3.3` | `MIT` | The Package Authors | [tailwindcss](https://tailwindcss.com) |
| `tapable` | `2.3.3` | `MIT` | Tobias Koppers @sokra | [tapable](https://github.com/webpack/tapable) |
| `three` | `0.187.0` | `MIT` | mrdoob | [three](https://threejs.org/) |
| `tinyexec` | `0.3.2` | `MIT` | James Garbutt | [tinyexec](https://github.com/tinylibs/tinyexec#readme) |
| `tinyglobby` | `0.2.17` | `MIT` | Superchupu | [tinyglobby](https://superchupu.dev/tinyglobby) |
| `to-regex-range` | `5.0.1` | `MIT` | Jon Schlinkert | [to-regex-range](https://github.com/micromatch/to-regex-range) |
| `trim-lines` | `3.0.1` | `MIT` | Titus Wormer | [trim-lines](https://github.com/wooorm/trim-lines#readme) |
| `trough` | `2.2.0` | `MIT` | Titus Wormer | [trough](https://github.com/wooorm/trough#readme) |
| `tsconfck` | `3.1.6` | `MIT` | dominikg | [tsconfck](https://github.com/dominikg/tsconfck/tree/main/packages/tsconfck#readme) |
| `type-fest` | `4.41.0` | `(MIT OR CC0-1.0)` | Sindre Sorhus | [type-fest](https://github.com/sindresorhus/type-fest#readme) |
| `typescript` | `5.9.3` | `Apache-2.0` | Microsoft Corp. | [typescript](https://www.typescriptlang.org/) |
| `ufo` | `1.6.4` | `MIT` | The Package Authors | [ufo](https://github.com/unjs/ufo#readme) |
| `ultrahtml` | `1.7.0` | `MIT` | Nate Moore | [ultrahtml](https://github.com/natemoo-re/ultrahtml#README) |
| `uncrypto` | `0.1.3` | `MIT` | The Package Authors | [uncrypto](https://github.com/unjs/uncrypto#readme) |
| `unified` | `11.0.5` | `MIT` | Titus Wormer | [unified](https://unifiedjs.com) |
| `unist-util-is` | `6.0.1` | `MIT` | Titus Wormer | [unist-util-is](https://github.com/syntax-tree/unist-util-is#readme) |
| `unist-util-modify-children` | `4.0.0` | `MIT` | Titus Wormer | [unist-util-modify-children](https://github.com/syntax-tree/unist-util-modify-children#readme) |
| `unist-util-position` | `5.0.0` | `MIT` | Titus Wormer | [unist-util-position](https://github.com/syntax-tree/unist-util-position#readme) |
| `unist-util-remove-position` | `5.0.0` | `MIT` | Titus Wormer | [unist-util-remove-position](https://github.com/syntax-tree/unist-util-remove-position#readme) |
| `unist-util-stringify-position` | `4.0.0` | `MIT` | Titus Wormer | [unist-util-stringify-position](https://github.com/syntax-tree/unist-util-stringify-position#readme) |
| `unist-util-visit` | `5.2.0` | `MIT` | Titus Wormer | [unist-util-visit](https://github.com/syntax-tree/unist-util-visit#readme) |
| `unist-util-visit-children` | `3.0.0` | `MIT` | Titus Wormer | [unist-util-visit-children](https://github.com/syntax-tree/unist-util-visit-children#readme) |
| `unist-util-visit-parents` | `6.1.0` | `MIT` | Titus Wormer | [unist-util-visit-parents](https://github.com/syntax-tree/unist-util-visit-parents#readme) |
| `unstorage` | `1.17.6` | `MIT` | The Package Authors | [unstorage](https://unstorage.unjs.io) |
| `update-browserslist-db` | `1.3.4` | `MIT` | Andrey Sitnik | [update-browserslist-db](https://github.com/browserslist/update-db#readme) |
| `vfile` | `6.0.3` | `MIT` | Titus Wormer | [vfile](https://github.com/vfile/vfile#readme) |
| `vfile-location` | `5.0.3` | `MIT` | Titus Wormer | [vfile-location](https://github.com/vfile/vfile-location#readme) |
| `vfile-message` | `4.0.3` | `MIT` | Titus Wormer | [vfile-message](https://github.com/vfile/vfile-message#readme) |
| `vite` | `6.4.5` | `MIT` | Evan You | [vite](https://vite.dev) |
| `vitefu` | `1.1.3` | `MIT` | The Package Authors | [vitefu](https://github.com/svitejs/vitefu#readme) |
| `web-namespaces` | `2.0.1` | `MIT` | Titus Wormer | [web-namespaces](https://github.com/wooorm/web-namespaces#readme) |
| `which-pm` | `3.0.1` | `MIT` | Zoltan Kochan | [which-pm](https://github.com/zkochan/packages/tree/main#readme) |
| `which-pm-runs` | `1.1.0` | `MIT` | Zoltan Kochan | [which-pm-runs](https://github.com/zkochan/packages/tree/main/which-pm-runs#readme) |
| `widest-line` | `5.0.0` | `MIT` | Sindre Sorhus | [widest-line](https://github.com/sindresorhus/widest-line#readme) |
| `wrap-ansi` | `9.0.2` | `MIT` | Sindre Sorhus | [wrap-ansi](https://github.com/chalk/wrap-ansi#readme) |
| `xxhash-wasm` | `1.1.0` | `MIT` | Michael Jungo | [xxhash-wasm](https://github.com/jungomi/xxhash-wasm#readme) |
| `yallist` | `3.1.1` | `ISC` | Isaac Z. Schlueter | [yallist](https://github.com/isaacs/yallist#readme) |
| `yaml` | `2.9.1` | `ISC` | Eemeli Aro | [yaml](https://eemeli.org/yaml/) |
| `yargs-parser` | `21.1.1` | `ISC` | Ben Coe | [yargs-parser](https://github.com/yargs/yargs-parser#readme) |
| `yocto-queue` | `1.2.2` | `MIT` | Sindre Sorhus | [yocto-queue](https://github.com/sindresorhus/yocto-queue#readme) |
| `yocto-spinner` | `0.2.3` | `MIT` | Sindre Sorhus | [yocto-spinner](https://github.com/sindresorhus/yocto-spinner#readme) |
| `yoctocolors` | `2.2.0` | `MIT` | Sindre Sorhus | [yoctocolors](https://github.com/sindresorhus/yoctocolors#readme) |
| `zod` | `3.25.76` | `MIT` | Colin McDonnell | [zod](https://zod.dev) |
| `zod-to-json-schema` | `3.25.2` | `ISC` | Stefan Terdell | [zod-to-json-schema](https://github.com/StefanTerdell/zod-to-json-schema#readme) |
| `zod-to-ts` | `1.2.0` | `MIT` | The Package Authors | [zod-to-ts](https://github.com/sachinraja/zod-to-ts#readme) |
| `zwitch` | `2.0.4` | `MIT` | Titus Wormer | [zwitch](https://github.com/wooorm/zwitch#readme) |

---

## 5. OpenTelemetry Collector Go Components

The following 96 Go modules are utilized within the AgentLoupe OpenTelemetry Collector distribution (`collector/`):

| Module | Version | SPDX License | Dependency Type | Module Repository |
| :--- | :--- | :--- | :--- | :--- |
| `cel.dev/expr` | `v0.25.3` | `Apache-2.0` | Indirect | [pkg.go.dev](https://pkg.go.dev/cel.dev/expr@v0.25.3) |
| `cloud.google.com/go/compute/metadata` | `v0.9.0` | `Apache-2.0` | Indirect | [pkg.go.dev](https://pkg.go.dev/cloud.google.com/go/compute/metadata@v0.9.0) |
| `github.com/cenkalti/backoff/v7` | `v7.0.3` | `MIT` | Indirect | [pkg.go.dev](https://pkg.go.dev/github.com/cenkalti/backoff/v7@v7.0.3) |
| `github.com/cespare/xxhash/v2` | `v2.3.0` | `MIT` | Indirect | [pkg.go.dev](https://pkg.go.dev/github.com/cespare/xxhash/v2@v2.3.0) |
| `github.com/cncf/xds/go` | `v0.0.0-20260202195803-dba9d589def2` | `Apache-2.0` | Indirect | [pkg.go.dev](https://pkg.go.dev/github.com/cncf/xds/go@v0.0.0-20260202195803-dba9d589def2) |
| `github.com/davecgh/go-spew` | `v1.1.1` | `ISC` | Indirect | [pkg.go.dev](https://pkg.go.dev/github.com/davecgh/go-spew@v1.1.1) |
| `github.com/envoyproxy/go-control-plane` | `v0.14.0` | `Apache-2.0` | Indirect | [pkg.go.dev](https://pkg.go.dev/github.com/envoyproxy/go-control-plane@v0.14.0) |
| `github.com/envoyproxy/go-control-plane/envoy` | `v1.39.1-0.20260819172001-e6e3fd93e4be` | `Apache-2.0` | Indirect | [pkg.go.dev](https://pkg.go.dev/github.com/envoyproxy/go-control-plane/envoy@v1.39.1-0.20260819172001-e6e3fd93e4be) |
| `github.com/envoyproxy/go-control-plane/ratelimit` | `v0.1.0` | `Apache-2.0` | Indirect | [pkg.go.dev](https://pkg.go.dev/github.com/envoyproxy/go-control-plane/ratelimit@v0.1.0) |
| `github.com/envoyproxy/protoc-gen-validate` | `v1.3.3` | `Apache-2.0` | Indirect | [pkg.go.dev](https://pkg.go.dev/github.com/envoyproxy/protoc-gen-validate@v1.3.3) |
| `github.com/go-jose/go-jose/v4` | `v4.1.4` | `Apache-2.0` | Indirect | [pkg.go.dev](https://pkg.go.dev/github.com/go-jose/go-jose/v4@v4.1.4) |
| `github.com/go-logr/logr` | `v1.4.4` | `Apache-2.0` | Indirect | [pkg.go.dev](https://pkg.go.dev/github.com/go-logr/logr@v1.4.4) |
| `github.com/go-logr/stdr` | `v1.2.2` | `Apache-2.0` | Indirect | [pkg.go.dev](https://pkg.go.dev/github.com/go-logr/stdr@v1.2.2) |
| `github.com/go-viper/mapstructure/v2` | `v2.5.0` | `MIT` | Indirect | [pkg.go.dev](https://pkg.go.dev/github.com/go-viper/mapstructure/v2@v2.5.0) |
| `github.com/gobwas/glob` | `v0.2.3` | `MIT` | Indirect | [pkg.go.dev](https://pkg.go.dev/github.com/gobwas/glob@v0.2.3) |
| `github.com/golang/glog` | `v1.2.5` | `Apache-2.0` | Indirect | [pkg.go.dev](https://pkg.go.dev/github.com/golang/glog@v1.2.5) |
| `github.com/golang/protobuf` | `v1.5.4` | `BSD-3-Clause` | Indirect | [pkg.go.dev](https://pkg.go.dev/github.com/golang/protobuf@v1.5.4) |
| `github.com/google/go-cmp` | `v0.7.0` | `BSD-3-Clause` | Indirect | [pkg.go.dev](https://pkg.go.dev/github.com/google/go-cmp@v0.7.0) |
| `github.com/google/gofuzz` | `v1.0.0` | `Apache-2.0` | Indirect | [pkg.go.dev](https://pkg.go.dev/github.com/google/gofuzz@v1.0.0) |
| `github.com/google/uuid` | `v1.6.0` | `BSD-3-Clause` | Indirect | [pkg.go.dev](https://pkg.go.dev/github.com/google/uuid@v1.6.0) |
| `github.com/GoogleCloudPlatform/opentelemetry-operations-go/detectors/gcp` | `v1.35.0` | `Apache-2.0` | Indirect | [pkg.go.dev](https://pkg.go.dev/github.com/GoogleCloudPlatform/opentelemetry-operations-go/detectors/gcp@v1.35.0) |
| `github.com/hashicorp/go-version` | `v1.9.0` | `MPL-2.0` | Indirect | [pkg.go.dev](https://pkg.go.dev/github.com/hashicorp/go-version@v1.9.0) |
| `github.com/hashicorp/golang-lru/v2` | `v2.0.7` | `MPL-2.0` | Indirect | [pkg.go.dev](https://pkg.go.dev/github.com/hashicorp/golang-lru/v2@v2.0.7) |
| `github.com/json-iterator/go` | `v1.1.12` | `MIT` | Indirect | [pkg.go.dev](https://pkg.go.dev/github.com/json-iterator/go@v1.1.12) |
| `github.com/knadh/koanf/maps` | `v0.1.3` | `MIT` | Indirect | [pkg.go.dev](https://pkg.go.dev/github.com/knadh/koanf/maps@v0.1.3) |
| `github.com/knadh/koanf/providers/confmap` | `v1.0.1` | `MIT` | Indirect | [pkg.go.dev](https://pkg.go.dev/github.com/knadh/koanf/providers/confmap@v1.0.1) |
| `github.com/knadh/koanf/v2` | `v2.4.1` | `MIT` | Indirect | [pkg.go.dev](https://pkg.go.dev/github.com/knadh/koanf/v2@v2.4.1) |
| `github.com/kr/pretty` | `v0.3.1` | `MIT` | Indirect | [pkg.go.dev](https://pkg.go.dev/github.com/kr/pretty@v0.3.1) |
| `github.com/kr/text` | `v0.2.0` | `MIT` | Indirect | [pkg.go.dev](https://pkg.go.dev/github.com/kr/text@v0.2.0) |
| `github.com/mitchellh/copystructure` | `v1.2.0` | `MIT` | Indirect | [pkg.go.dev](https://pkg.go.dev/github.com/mitchellh/copystructure@v1.2.0) |
| `github.com/mitchellh/reflectwalk` | `v1.0.2` | `MIT` | Indirect | [pkg.go.dev](https://pkg.go.dev/github.com/mitchellh/reflectwalk@v1.0.2) |
| `github.com/modern-go/concurrent` | `v0.0.0-20180306012644-bacd9c7ef1dd` | `Apache-2.0` | Indirect | [pkg.go.dev](https://pkg.go.dev/github.com/modern-go/concurrent@v0.0.0-20180306012644-bacd9c7ef1dd) |
| `github.com/modern-go/reflect2` | `v1.0.3-0.20250322232337-35a7c28c31ee` | `Apache-2.0` | Indirect | [pkg.go.dev](https://pkg.go.dev/github.com/modern-go/reflect2@v1.0.3-0.20250322232337-35a7c28c31ee) |
| `github.com/planetscale/vtprotobuf` | `v0.6.1-0.20240319094008-0393e58bdf10` | `BSD-3-Clause` | Indirect | [pkg.go.dev](https://pkg.go.dev/github.com/planetscale/vtprotobuf@v0.6.1-0.20240319094008-0393e58bdf10) |
| `github.com/pmezard/go-difflib` | `v1.0.0` | `BSD-3-Clause` | Indirect | [pkg.go.dev](https://pkg.go.dev/github.com/pmezard/go-difflib@v1.0.0) |
| `github.com/rogpeppe/go-internal` | `v1.14.1` | `BSD-3-Clause` | Indirect | [pkg.go.dev](https://pkg.go.dev/github.com/rogpeppe/go-internal@v1.14.1) |
| `github.com/spiffe/go-spiffe/v2` | `v2.8.1` | `Apache-2.0` | Indirect | [pkg.go.dev](https://pkg.go.dev/github.com/spiffe/go-spiffe/v2@v2.8.1) |
| `github.com/stretchr/objx` | `v0.5.3` | `MIT` | Indirect | [pkg.go.dev](https://pkg.go.dev/github.com/stretchr/objx@v0.5.3) |
| `github.com/stretchr/testify` | `v1.12.1` | `MIT` | Indirect | [pkg.go.dev](https://pkg.go.dev/github.com/stretchr/testify@v1.12.1) |
| `go.opentelemetry.io/auto/sdk` | `v1.2.1` | `Apache-2.0` | Indirect | [pkg.go.dev](https://pkg.go.dev/go.opentelemetry.io/auto/sdk@v1.2.1) |
| `go.opentelemetry.io/collector/client` | `v1.71.0` | `Apache-2.0` | Indirect | [pkg.go.dev](https://pkg.go.dev/go.opentelemetry.io/collector/client@v1.71.0) |
| `go.opentelemetry.io/collector/component` | `v1.71.0` | `Apache-2.0` | Indirect | [pkg.go.dev](https://pkg.go.dev/go.opentelemetry.io/collector/component@v1.71.0) |
| `go.opentelemetry.io/collector/component/componenttest` | `v0.165.0` | `Apache-2.0` | Indirect | [pkg.go.dev](https://pkg.go.dev/go.opentelemetry.io/collector/component/componenttest@v0.165.0) |
| `go.opentelemetry.io/collector/config/configoptional` | `v1.71.0` | `Apache-2.0` | Indirect | [pkg.go.dev](https://pkg.go.dev/go.opentelemetry.io/collector/config/configoptional@v1.71.0) |
| `go.opentelemetry.io/collector/config/configretry` | `v1.71.0` | `Apache-2.0` | Indirect | [pkg.go.dev](https://pkg.go.dev/go.opentelemetry.io/collector/config/configretry@v1.71.0) |
| `go.opentelemetry.io/collector/confmap` | `v1.71.0` | `Apache-2.0` | Indirect | [pkg.go.dev](https://pkg.go.dev/go.opentelemetry.io/collector/confmap@v1.71.0) |
| `go.opentelemetry.io/collector/consumer` | `v1.71.0` | `Apache-2.0` | Indirect | [pkg.go.dev](https://pkg.go.dev/go.opentelemetry.io/collector/consumer@v1.71.0) |
| `go.opentelemetry.io/collector/consumer/consumererror` | `v0.165.0` | `Apache-2.0` | Indirect | [pkg.go.dev](https://pkg.go.dev/go.opentelemetry.io/collector/consumer/consumererror@v0.165.0) |
| `go.opentelemetry.io/collector/consumer/consumertest` | `v0.165.0` | `Apache-2.0` | Indirect | [pkg.go.dev](https://pkg.go.dev/go.opentelemetry.io/collector/consumer/consumertest@v0.165.0) |
| `go.opentelemetry.io/collector/consumer/xconsumer` | `v0.165.0` | `Apache-2.0` | Indirect | [pkg.go.dev](https://pkg.go.dev/go.opentelemetry.io/collector/consumer/xconsumer@v0.165.0) |
| `go.opentelemetry.io/collector/exporter` | `v1.71.0` | `Apache-2.0` | Indirect | [pkg.go.dev](https://pkg.go.dev/go.opentelemetry.io/collector/exporter@v1.71.0) |
| `go.opentelemetry.io/collector/exporter/exporterhelper` | `v0.165.0` | `Apache-2.0` | Indirect | [pkg.go.dev](https://pkg.go.dev/go.opentelemetry.io/collector/exporter/exporterhelper@v0.165.0) |
| `go.opentelemetry.io/collector/exporter/exportertest` | `v0.165.0` | `Apache-2.0` | Indirect | [pkg.go.dev](https://pkg.go.dev/go.opentelemetry.io/collector/exporter/exportertest@v0.165.0) |
| `go.opentelemetry.io/collector/exporter/xexporter` | `v0.165.0` | `Apache-2.0` | Indirect | [pkg.go.dev](https://pkg.go.dev/go.opentelemetry.io/collector/exporter/xexporter@v0.165.0) |
| `go.opentelemetry.io/collector/extension` | `v1.71.0` | `Apache-2.0` | Indirect | [pkg.go.dev](https://pkg.go.dev/go.opentelemetry.io/collector/extension@v1.71.0) |
| `go.opentelemetry.io/collector/extension/extensiontest` | `v0.165.0` | `Apache-2.0` | Indirect | [pkg.go.dev](https://pkg.go.dev/go.opentelemetry.io/collector/extension/extensiontest@v0.165.0) |
| `go.opentelemetry.io/collector/extension/xextension` | `v0.165.0` | `Apache-2.0` | Indirect | [pkg.go.dev](https://pkg.go.dev/go.opentelemetry.io/collector/extension/xextension@v0.165.0) |
| `go.opentelemetry.io/collector/featuregate` | `v1.71.0` | `Apache-2.0` | Indirect | [pkg.go.dev](https://pkg.go.dev/go.opentelemetry.io/collector/featuregate@v1.71.0) |
| `go.opentelemetry.io/collector/internal/componentalias` | `v0.165.0` | `Apache-2.0` | Indirect | [pkg.go.dev](https://pkg.go.dev/go.opentelemetry.io/collector/internal/componentalias@v0.165.0) |
| `go.opentelemetry.io/collector/internal/telemetry` | `v0.165.0` | `Apache-2.0` | Indirect | [pkg.go.dev](https://pkg.go.dev/go.opentelemetry.io/collector/internal/telemetry@v0.165.0) |
| `go.opentelemetry.io/collector/internal/testutil` | `v0.165.0` | `Apache-2.0` | Indirect | [pkg.go.dev](https://pkg.go.dev/go.opentelemetry.io/collector/internal/testutil@v0.165.0) |
| `go.opentelemetry.io/collector/pdata` | `v1.71.0` | `Apache-2.0` | Indirect | [pkg.go.dev](https://pkg.go.dev/go.opentelemetry.io/collector/pdata@v1.71.0) |
| `go.opentelemetry.io/collector/pdata/pprofile` | `v0.165.0` | `Apache-2.0` | Indirect | [pkg.go.dev](https://pkg.go.dev/go.opentelemetry.io/collector/pdata/pprofile@v0.165.0) |
| `go.opentelemetry.io/collector/pdata/testdata` | `v0.165.0` | `Apache-2.0` | Indirect | [pkg.go.dev](https://pkg.go.dev/go.opentelemetry.io/collector/pdata/testdata@v0.165.0) |
| `go.opentelemetry.io/collector/pdata/xpdata` | `v0.165.0` | `Apache-2.0` | Indirect | [pkg.go.dev](https://pkg.go.dev/go.opentelemetry.io/collector/pdata/xpdata@v0.165.0) |
| `go.opentelemetry.io/collector/pipeline` | `v1.71.0` | `Apache-2.0` | Indirect | [pkg.go.dev](https://pkg.go.dev/go.opentelemetry.io/collector/pipeline@v1.71.0) |
| `go.opentelemetry.io/collector/pipeline/xpipeline` | `v0.165.0` | `Apache-2.0` | Indirect | [pkg.go.dev](https://pkg.go.dev/go.opentelemetry.io/collector/pipeline/xpipeline@v0.165.0) |
| `go.opentelemetry.io/collector/receiver` | `v1.71.0` | `Apache-2.0` | Indirect | [pkg.go.dev](https://pkg.go.dev/go.opentelemetry.io/collector/receiver@v1.71.0) |
| `go.opentelemetry.io/collector/receiver/receivertest` | `v0.165.0` | `Apache-2.0` | Indirect | [pkg.go.dev](https://pkg.go.dev/go.opentelemetry.io/collector/receiver/receivertest@v0.165.0) |
| `go.opentelemetry.io/collector/receiver/xreceiver` | `v0.165.0` | `Apache-2.0` | Indirect | [pkg.go.dev](https://pkg.go.dev/go.opentelemetry.io/collector/receiver/xreceiver@v0.165.0) |
| `go.opentelemetry.io/contrib/detectors/gcp` | `v1.45.0` | `Apache-2.0` | Indirect | [pkg.go.dev](https://pkg.go.dev/go.opentelemetry.io/contrib/detectors/gcp@v1.45.0) |
| `go.opentelemetry.io/otel` | `v1.47.0` | `Apache-2.0` | Indirect | [pkg.go.dev](https://pkg.go.dev/go.opentelemetry.io/otel@v1.47.0) |
| `go.opentelemetry.io/otel/log` | `v1.47.0` | `Apache-2.0` | Indirect | [pkg.go.dev](https://pkg.go.dev/go.opentelemetry.io/otel/log@v1.47.0) |
| `go.opentelemetry.io/otel/metric` | `v1.47.0` | `Apache-2.0` | Indirect | [pkg.go.dev](https://pkg.go.dev/go.opentelemetry.io/otel/metric@v1.47.0) |
| `go.opentelemetry.io/otel/metric/x` | `v0.69.0` | `Apache-2.0` | Indirect | [pkg.go.dev](https://pkg.go.dev/go.opentelemetry.io/otel/metric/x@v0.69.0) |
| `go.opentelemetry.io/otel/sdk` | `v1.47.0` | `Apache-2.0` | Indirect | [pkg.go.dev](https://pkg.go.dev/go.opentelemetry.io/otel/sdk@v1.47.0) |
| `go.opentelemetry.io/otel/sdk/metric` | `v1.47.0` | `Apache-2.0` | Indirect | [pkg.go.dev](https://pkg.go.dev/go.opentelemetry.io/otel/sdk/metric@v1.47.0) |
| `go.opentelemetry.io/otel/trace` | `v1.47.0` | `Apache-2.0` | Indirect | [pkg.go.dev](https://pkg.go.dev/go.opentelemetry.io/otel/trace@v1.47.0) |
| `go.opentelemetry.io/proto/slim/otlp` | `v1.11.1` | `Apache-2.0` | Indirect | [pkg.go.dev](https://pkg.go.dev/go.opentelemetry.io/proto/slim/otlp@v1.11.1) |
| `go.opentelemetry.io/proto/slim/otlp/collector/profiles/v1development` | `v0.4.1` | `Apache-2.0` | Indirect | [pkg.go.dev](https://pkg.go.dev/go.opentelemetry.io/proto/slim/otlp/collector/profiles/v1development@v0.4.1) |
| `go.opentelemetry.io/proto/slim/otlp/profiles/v1development` | `v0.4.1` | `Apache-2.0` | Indirect | [pkg.go.dev](https://pkg.go.dev/go.opentelemetry.io/proto/slim/otlp/profiles/v1development@v0.4.1) |
| `go.uber.org/goleak` | `v1.3.0` | `MIT` | Indirect | [pkg.go.dev](https://pkg.go.dev/go.uber.org/goleak@v1.3.0) |
| `go.uber.org/multierr` | `v1.11.0` | `MIT` | Indirect | [pkg.go.dev](https://pkg.go.dev/go.uber.org/multierr@v1.11.0) |
| `go.uber.org/zap` | `v1.28.0` | `MIT` | Indirect | [pkg.go.dev](https://pkg.go.dev/go.uber.org/zap@v1.28.0) |
| `go.yaml.in/yaml/v3` | `v3.0.6` | `Apache-2.0` | Indirect | [pkg.go.dev](https://pkg.go.dev/go.yaml.in/yaml/v3@v3.0.6) |
| `golang.org/x/net` | `v0.60.0` | `BSD-3-Clause` | Indirect | [pkg.go.dev](https://pkg.go.dev/golang.org/x/net@v0.60.0) |
| `golang.org/x/oauth2` | `v0.36.0` | `BSD-3-Clause` | Indirect | [pkg.go.dev](https://pkg.go.dev/golang.org/x/oauth2@v0.36.0) |
| `golang.org/x/sync` | `v0.23.0` | `BSD-3-Clause` | Indirect | [pkg.go.dev](https://pkg.go.dev/golang.org/x/sync@v0.23.0) |
| `golang.org/x/sys` | `v0.48.0` | `BSD-3-Clause` | Indirect | [pkg.go.dev](https://pkg.go.dev/golang.org/x/sys@v0.48.0) |
| `golang.org/x/text` | `v0.42.0` | `BSD-3-Clause` | Indirect | [pkg.go.dev](https://pkg.go.dev/golang.org/x/text@v0.42.0) |
| `gonum.org/v1/gonum` | `v0.17.0` | `BSD-3-Clause` | Indirect | [pkg.go.dev](https://pkg.go.dev/gonum.org/v1/gonum@v0.17.0) |
| `google.golang.org/genproto/googleapis/api` | `v0.0.0-20260817212433-ac3dfec99bb1` | `Apache-2.0` | Indirect | [pkg.go.dev](https://pkg.go.dev/google.golang.org/genproto/googleapis/api@v0.0.0-20260817212433-ac3dfec99bb1) |
| `google.golang.org/genproto/googleapis/rpc` | `v0.0.0-20260817212433-ac3dfec99bb1` | `Apache-2.0` | Indirect | [pkg.go.dev](https://pkg.go.dev/google.golang.org/genproto/googleapis/rpc@v0.0.0-20260817212433-ac3dfec99bb1) |
| `google.golang.org/grpc` | `v1.85.0` | `Apache-2.0` | Indirect | [pkg.go.dev](https://pkg.go.dev/google.golang.org/grpc@v1.85.0) |
| `google.golang.org/protobuf` | `v1.36.12` | `BSD-3-Clause` | Indirect | [pkg.go.dev](https://pkg.go.dev/google.golang.org/protobuf@v1.36.12) |
| `gopkg.in/check.v1` | `v1.0.0-20201130134442-10cb98267c6c` | `BSD-2-Clause` | Indirect | [pkg.go.dev](https://pkg.go.dev/gopkg.in/check.v1@v1.0.0-20201130134442-10cb98267c6c) |

---

## 6. SPDX License References

The complete terms and conditions of each referenced license can be retrieved from standard SPDX registries:

- **MIT License (`MIT`)**: [https://spdx.org/licenses/MIT.html](https://spdx.org/licenses/MIT.html)
- **Apache License 2.0 (`Apache-2.0`)**: [https://spdx.org/licenses/Apache-2.0.html](https://spdx.org/licenses/Apache-2.0.html)
- **BSD 3-Clause "New" or "Revised" License (`BSD-3-Clause`)**: [https://spdx.org/licenses/BSD-3-Clause.html](https://spdx.org/licenses/BSD-3-Clause.html)
- **BSD 2-Clause "Simplified" License (`BSD-2-Clause`)**: [https://spdx.org/licenses/BSD-2-Clause.html](https://spdx.org/licenses/BSD-2-Clause.html)
- **ISC License (`ISC`)**: [https://spdx.org/licenses/ISC.html](https://spdx.org/licenses/ISC.html)
- **Python Software Foundation License 2.0 (`PSF-2.0`)**: [https://spdx.org/licenses/PSF-2.0.html](https://spdx.org/licenses/PSF-2.0.html)
- **Mozilla Public License 2.0 (`MPL-2.0`)**: [https://spdx.org/licenses/MPL-2.0.html](https://spdx.org/licenses/MPL-2.0.html)
- **The Unlicense (`Unlicense`)**: [https://spdx.org/licenses/Unlicense.html](https://spdx.org/licenses/Unlicense.html)
- **Creative Commons Zero 1.0 (`CC0-1.0`)**: [https://spdx.org/licenses/CC0-1.0.html](https://spdx.org/licenses/CC0-1.0.html)
- **Creative Commons Attribution 4.0 (`CC-BY-4.0`)**: [https://spdx.org/licenses/CC-BY-4.0.html](https://spdx.org/licenses/CC-BY-4.0.html)
- **Blue Oak Model License 1.0.0 (`BlueOak-1.0.0`)**: [https://blueoakcouncil.org/license/1.0.0](https://blueoakcouncil.org/license/1.0.0)
