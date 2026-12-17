"""Cliente Python para a ESCO Web Service API (REST/JSON-HAL).

Base pública: https://ec.europa.eu/esco/api  (sem autenticação).
Para uma instância local (Docker/Tomcat), troque `base_url`, ex.: http://localhost:8080/esco/api
"""
from __future__ import annotations

import hashlib
import json
import logging
import time
from pathlib import Path
from typing import Any, Iterator

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

log = logging.getLogger("esco")

DEFAULT_BASE_URL = "https://ec.europa.eu/esco/api"

# Relações usadas em /resource/related e nos `_links` dos recursos.
# (os nomes de ocupação->skill vêm da doc; os de skill->ocupação devem ser confirmados
#  com `uv run esco-diagnostico`)
REL_ESSENTIAL_SKILL = "hasEssentialSkill"
REL_OPTIONAL_SKILL = "hasOptionalSkill"
REL_ESSENTIAL_FOR_OCC = "isEssentialForOccupation"
REL_OPTIONAL_FOR_OCC = "isOptionalForOccupation"
REL_BROADER = "hasBroaderTransitive"


class EscoError(RuntimeError):
    def __init__(self, msg: str, status: int | None = None):
        super().__init__(msg)
        self.status = status


class EscoClient:
    def __init__(
        self,
        base_url: str = DEFAULT_BASE_URL,
        language: str = "pt",
        version: str = "latest",   # ex.: "v1.2.1" para fixar a versão do dataset
        timeout: float = 30.0,
        min_interval: float = 0.0,  # segundos entre requisições (cortesia)
        cache_dir: str | Path | None = None,  # cache em disco das respostas JSON
    ):
        self.base_url = base_url.rstrip("/")
        self.language = language
        self.version = version
        self.timeout = timeout
        self.min_interval = min_interval
        self.cache_dir = Path(cache_dir) if cache_dir else None
        self._last = 0.0

        self.session = requests.Session()
        self.session.headers.update({"Accept": "application/json"})
        retry = Retry(
            total=4,
            backoff_factor=1.0,
            status_forcelist=(429, 502, 503, 504),
            raise_on_status=False,
            allowed_methods=("GET",),
            respect_retry_after_header=True,
        )
        self.session.mount("https://", HTTPAdapter(max_retries=retry))
        self.session.mount("http://", HTTPAdapter(max_retries=retry))

    # ------------------------------------------------------------------ core
    def _cache_file(self, path: str, params: dict) -> Path | None:
        if not self.cache_dir:
            return None
        raw = json.dumps([self.base_url, path, sorted(params.items())], default=str)
        return self.cache_dir / f"{hashlib.sha1(raw.encode()).hexdigest()}.json"

    def _get(self, path: str, **params: Any) -> dict:
        params.setdefault("language", self.language)
        params.setdefault("selectedVersion", self.version)
        params = {k: v for k, v in params.items() if v is not None}

        cache_file = self._cache_file(path, params)
        if cache_file and cache_file.exists():
            return json.loads(cache_file.read_text(encoding="utf-8"))

        wait = self.min_interval - (time.monotonic() - self._last)
        if wait > 0:
            time.sleep(wait)
        resp = self.session.get(f"{self.base_url}{path}", params=params, timeout=self.timeout)
        if resp.status_code == 500:  # pode ser transitório; erros de dados do servidor repetem igual
            time.sleep(1.0)
            resp = self.session.get(f"{self.base_url}{path}", params=params, timeout=self.timeout)
        self._last = time.monotonic()

        if not resp.ok:
            raise EscoError(f"{resp.status_code} em {resp.url}: {resp.text[:300]}", status=resp.status_code)
        data = resp.json()

        if cache_file:
            cache_file.parent.mkdir(parents=True, exist_ok=True)
            cache_file.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        return data

    # --------------------------------------------------------------- search
    def search(
        self,
        text: str | None = None,
        type: str | list[str] | None = "occupation",  # "occupation" | "skill" | "concept"...
        limit: int = 20,
        offset: int = 0,
        full: bool = False,
        **extra: Any,
    ) -> dict:
        """GET /search. `offset` é número de página (0, 1, 2...), não de itens.
        Sem `text`, a API devolve tudo ordenado por rótulo (útil para baixar o catálogo)."""
        return self._get(
            "/search", text=text, type=type, limit=limit, offset=offset, full=str(full).lower(), **extra
        )

    def search_results(self, *args: Any, **kwargs: Any) -> list[dict]:
        data = self.search(*args, **kwargs)
        return data.get("_embedded", {}).get("results", [])

    def iter_search(self, text: str | None, type: str = "occupation", page_size: int = 50,
                    max_pages: int = 20, full: bool = False) -> Iterator[dict]:
        for page in range(max_pages):
            results = self.search_results(text, type=type, limit=page_size, offset=page, full=full)
            if not results:
                return
            yield from results
            if len(results) < page_size:
                return

    def suggest(self, text: str, type: str = "occupation", limit: int = 10) -> list[dict]:
        """Autocomplete (GET /suggest2)."""
        data = self._get("/suggest2", text=text, type=type, limit=limit)
        return data.get("_embedded", {}).get("results", [])

    # ------------------------------------------------------------- resources
    def occupation(self, uri: str) -> dict:
        return self._get("/resource/occupation", uri=uri)

    def skill(self, uri: str) -> dict:
        return self._get("/resource/skill", uri=uri)

    def concept(self, uri: str) -> dict:
        return self._get("/resource/concept", uri=uri)

    def related(self, uri: str, relation: str, limit: int = 100, offset: int = 0) -> dict:
        """GET /resource/related — ex.: relation='hasEssentialSkill' numa ocupação."""
        return self._get("/resource/related", uri=uri, relation=relation, limit=limit, offset=offset)

    # ------------------------------------------------------------ conveniência
    def _linked(self, kind: str, uri: str, relation: str) -> list[dict]:
        """Itens ligados a um recurso por `relation`, tolerante ao formato HAL.

        1) tenta `_links[relation]` do próprio recurso (1 chamada);
        2) senão, cai para /resource/related (paginado).
        """
        res = self._get(f"/resource/{kind}", uri=uri)
        links = res.get("_links", {}).get(relation)
        if links:
            if isinstance(links, dict):
                links = [links]
            return [_item(l) for l in links]

        items: list[dict] = []
        try:
            for page in range(5):
                rel = self.related(uri, relation, limit=100, offset=page)
                emb = rel.get("_embedded", {})
                got = emb.get("results") if isinstance(emb.get("results"), list) else list(emb.values())
                got = [g for g in got if isinstance(g, dict)]
                items += [_item(g) for g in got]
                if len(got) < 100:
                    break
        except EscoError as e:
            log.warning("relação %s indisponível para %s: %s", relation, uri, e)
        return items

    def skills_of_occupation(self, uri: str, relation: str = REL_ESSENTIAL_SKILL) -> list[dict]:
        return self._linked("occupation", uri, relation)

    def occupations_of_skill(self, uri: str, relation: str = REL_ESSENTIAL_FOR_OCC) -> list[dict]:
        return self._linked("skill", uri, relation)


def _item(d: dict) -> dict:
    return {
        "uri": d.get("uri"),
        "title": d.get("title") or label(d),
        "skillType": d.get("skillType"),
    }


def label(result: dict, lang: str | None = None) -> str:
    """Rótulo legível de um resultado/recurso. Prefere `title` (já vem no idioma pedido);
    `preferredLabel` é um dict com TODOS os idiomas da ESCO, então escolhe-se pelo código."""
    if result.get("title"):
        return result["title"]
    pl = result.get("preferredLabel")
    if isinstance(pl, dict):
        for k in ([lang] if lang else []) + ["pt", "en", "en-us"]:
            if pl.get(k):
                return pl[k]
        return ""
    return pl or ""
