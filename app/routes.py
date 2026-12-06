from collections.abc import Awaitable, Sequence
from typing import TypeVar
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse, RedirectResponse

from app.catalog import Catalog
from app.filters import parse_filters, parse_page
from app.models import Provider
from app.navigation import back_target, remember_list
from app.templating import APP_NAME, NO_STORE, POPULAR_PROVIDERS, VARY_HX, VISIBLE_PROVIDERS, is_htmx, templates
from app.tmdb.client import TMDBError
from app.tracking.routes import page_tracking
from app.tracking.service import TrackingService

router = APIRouter()

T = TypeVar("T")


def get_catalog(request: Request) -> Catalog:
    return request.app.state.catalog


def query_dict(request: Request) -> dict[str, list[str]]:
    query: dict[str, list[str]] = {}
    for key, value in request.query_params.multi_items():
        query.setdefault(key, []).append(value)
    return query


def next_page_url(path: str, query_items: Sequence[tuple[str, str]], next_page: int) -> str:
    items = [(k, v) for k, v in query_items if k != "pagina"] + [("pagina", str(next_page))]
    return f"{path}?{urlencode(items)}"


async def _or_none(call: Awaitable[T]) -> T | None:
    """Listas auxiliares (serviços, gêneros) não derrubam a página quando a TMDB falha."""
    try:
        return await call
    except TMDBError:
        return None


def split_providers(providers: Sequence[Provider], selected: Sequence[int],
                    limit: int = VISIBLE_PROVIDERS) -> tuple[list[Provider], list[Provider]]:
    """Os `limit` primeiros ficam na faixa visível, mais qualquer serviço selecionado que estaria escondido.
    Os populares vão à frente; o resto segue a ordem da TMDB."""
    rank = {pid: i for i, pid in enumerate(POPULAR_PROVIDERS)}
    providers = sorted(providers, key=lambda p: rank.get(p.id, len(rank)))
    visible = [p for i, p in enumerate(providers) if i < limit or p.id in selected]
    rest = [p for i, p in enumerate(providers) if i >= limit and p.id not in selected]
    return visible, rest


@router.get("/favicon.ico", include_in_schema=False)
async def favicon():
    """Quem pede o /favicon.ico direto (sem ler o <link rel="icon">) vai para o SVG."""
    return RedirectResponse("/static/favicon.svg", status_code=301)


@router.get("/manifest.webmanifest", include_in_schema=False)
async def manifest():
    """Torna o site instalável na tela inicial do celular (sem service worker: o app precisa de internet)."""
    icon = "/static/icons/"
    return JSONResponse({
        "name": APP_NAME, "short_name": APP_NAME, "lang": "pt-BR", "id": "/", "start_url": "/", "scope": "/",
        "display": "standalone", "background_color": "#0e1430", "theme_color": "#0e1430",
        "description": "Onde parei: séries no streaming do Brasil, marcações e episódios.",
        "icons": [
            {"src": f"{icon}icon-192.png", "sizes": "192x192", "type": "image/png", "purpose": "any"},
            {"src": f"{icon}icon-512.png", "sizes": "512x512", "type": "image/png", "purpose": "any"},
            {"src": f"{icon}icon-maskable-512.png", "sizes": "512x512", "type": "image/png", "purpose": "maskable"},
        ],
    }, media_type="application/manifest+json", headers={"Cache-Control": "public, max-age=3600"})


@router.get("/")
async def catalog_page(request: Request, catalog: Catalog = Depends(get_catalog),
                       tracking: TrackingService = Depends(page_tracking)):
    filters = parse_filters(query_dict(request))
    page = await catalog.discover(filters)
    context = {
        "filters": filters,
        "page": page,
        "marks": await tracking.marks_for([card.id for card in page.items]),
        "has_next": page.page < page.total_pages,
        "next_url": next_page_url(request.url.path, request.query_params.multi_items(), page.page + 1),
    }
    if is_htmx(request):
        template = "_cartoes.html" if filters.page > 1 else "_grade.html"
        return remember_list(request, templates.TemplateResponse(request, template, context | {"oob": True},
                                                                 headers=VARY_HX))

    providers = await _or_none(catalog.providers())
    visible, rest = split_providers(providers or (), filters.providers)
    context |= {
        "providers": providers,
        "visible_providers": visible,
        "more_providers": rest,
        "genres": await _or_none(catalog.genres()),
        "spotlight": await _or_none(catalog.spotlight()),
    }
    return remember_list(request, templates.TemplateResponse(request, "catalogo.html", context, headers=VARY_HX))


@router.get("/buscar")
async def search_page(request: Request, catalog: Catalog = Depends(get_catalog),
                      tracking: TrackingService = Depends(page_tracking)):
    q = request.query_params.get("q", "").strip()
    if not q:
        return RedirectResponse("/", status_code=303)
    page_number = parse_page(request.query_params.getlist("pagina"))
    page = await catalog.search(q, page_number)
    context = {
        "q": q,
        "page": page,
        "marks": await tracking.marks_for([card.id for card in page.items]),
        "has_next": page.page < page.total_pages,
        "next_url": next_page_url(request.url.path, request.query_params.multi_items(), page.page + 1),
    }
    if is_htmx(request) and page_number > 1:
        return remember_list(request, templates.TemplateResponse(request, "_cartoes.html", context, headers=VARY_HX))
    return remember_list(request, templates.TemplateResponse(request, "busca.html", context, headers=VARY_HX))


@router.get("/serie/{series_id:int}")
async def series_page(request: Request, series_id: int, catalog: Catalog = Depends(get_catalog),
                      tracking: TrackingService = Depends(page_tracking)):
    serie = await catalog.detail(series_id)
    context = {"serie": serie, "series_id": serie.id, "tracking": await tracking.series(serie)}
    back_url, back_is_previous = back_target(request)
    context |= {"back_url": back_url, "back_is_previous": back_is_previous}
    return templates.TemplateResponse(request, "serie.html", context, headers=NO_STORE)
