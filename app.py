import json
from datetime import datetime

import requests
import streamlit as st
from bs4 import BeautifulSoup

API = "https://www.cheapshark.com/api/1.0"
STEAM_API = "https://store.steampowered.com/api/appdetails"
STEAM_STORE = "https://store.steampowered.com/app/"

SORTS = {
    "Melhores ofertas": "DealRating",
    "Maior Metacritic": "Metacritic",
    "Mais avaliados (Steam)": "Reviews",
    "Maior economia": "Savings",
    "Menor preço": "Price",
    "Lançamentos recentes": "Release",
    "Título (A-Z)": "Title",
}
PAGE_SIZES = [10, 20, 40, 60]


# ---- API ----

@st.cache_data(ttl=86400, show_spinner=False)
def fetch_stores():
    try:
        return requests.get(f"{API}/stores", timeout=15).json()
    except requests.RequestException:
        return []


@st.cache_data(ttl=600, show_spinner=False)
def fetch_deals(title, store_id, sort_by, desc, page, page_size):
    params = {"pageNumber": page - 1, "pageSize": page_size,
              "sortBy": sort_by, "desc": "1" if desc else "0"}
    if title: params["title"] = title
    if store_id: params["storeID"] = store_id
    r = requests.get(f"{API}/deals", params=params, timeout=20)
    r.raise_for_status()
    return r.json(), int(r.headers.get("X-Total-Page-Count", 1))


@st.cache_data(ttl=600, show_spinner=False)
def fetch_game(gid):
    r = requests.get(f"{API}/games", params={"id": gid}, timeout=15)
    r.raise_for_status()
    return r.json()


@st.cache_data(ttl=3600, show_spinner=False)
def fetch_usd_brl():
    try:
        r = requests.get("https://economia.awesomeapi.com.br/json/last/USD-BRL", timeout=10)
        return float(r.json()["USDBRL"]["bid"])
    except (requests.RequestException, ValueError, KeyError):
        return 5.0


@st.cache_data(ttl=3600, show_spinner=False)
def fetch_steam(steam_id):
    if not steam_id: return None
    try:
        r = requests.get(STEAM_API,
                         params={"appids": steam_id, "l": "portuguese", "cc": "br"},
                         timeout=15)
        d = r.json().get(str(steam_id), {})
        return d.get("data") if d.get("success") else None
    except (requests.RequestException, ValueError):
        return None


# ---- Helpers ----

def html_to_text(html):
    if not html: return ""
    soup = BeautifulSoup(html, "html.parser")
    for br in soup.find_all("br"): br.replace_with("\n")
    for li in soup.find_all("li"): li.insert_before("• ")
    return "\n".join(l.strip() for l in soup.get_text("\n").splitlines() if l.strip())


def badge(text, color):
    return (f"<span style='background:{color};color:white;padding:4px 12px;"
            f"border-radius:6px;font-weight:bold'>{text}</span>")


def metacritic_html(score):
    try:
        s = int(score or 0)
        if s <= 0: raise ValueError
        c = "#6c3" if s >= 75 else "#fc3" if s >= 50 else "#f33"
        return badge(f"Metacritic {s}", c)
    except (TypeError, ValueError):
        return "<span style='color:#888'>Metacritic —</span>"


def steam_html(pct, txt):
    try:
        p = int(pct or 0)
        if p <= 0 or not txt: raise ValueError
        c = "#6c3" if p >= 80 else "#fc3" if p >= 50 else "#f33"
        return badge(f"Steam {p}% {txt}", c)
    except (TypeError, ValueError):
        return "<span style='color:#888'>Steam —</span>"


def price(v):
    try:
        brl = float(v) * fetch_usd_brl()
        s = f"{brl:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
        return f"R\\${s}"
    except (TypeError, ValueError):
        return "—"


def release(ts):
    try:
        t = int(ts or 0)
        return datetime.fromtimestamp(t).strftime("%d/%m/%Y") if t > 0 else "—"
    except (TypeError, ValueError):
        return "—"


def deal_url(d):
    return f"https://www.cheapshark.com/redirect?dealID={d}"


# ---- UI ----

def render_card(deal, stores):
    with st.container(border=True):
        c1, c2 = st.columns([1, 3])
        with c1:
            if deal.get("thumb"): st.image(deal["thumb"], use_container_width=True)
        with c2:
            st.markdown(f"### {deal.get('title', 'Sem título')}")
            r1, r2 = st.columns(2)
            r1.markdown(metacritic_html(deal.get("metacriticScore")), unsafe_allow_html=True)
            r2.markdown(steam_html(deal.get("steamRatingPercent"), deal.get("steamRatingText")),
                        unsafe_allow_html=True)

            sale, normal = price(deal.get("salePrice")), price(deal.get("normalPrice"))
            store = stores.get(deal.get("storeID"), {}).get("storeName", "Loja")
            if sale != normal:
                st.markdown(f"💰 :green[{sale}] - {normal}  •  {store}")
            else:
                st.markdown(f"💰 {sale}  •  {store}")
            st.caption(f"📅 {release(deal.get('releaseDate'))}")

            b1, b2 = st.columns(2)
            if b1.button("Ver detalhes →", key=f"d_{deal.get('dealID')}"):
                st.session_state.update(sel_gid=deal.get("gameID"),
                                        sel_sid=deal.get("steamAppID"),
                                        sel_title=deal.get("title"))
                st.rerun()
            b2.markdown(f"[**Ir para a oferta ↗**]({deal_url(deal.get('dealID'))})")


def render_pagination(page, total, slot):
    if total <= 0: return
    c = st.columns([1, 1, 3, 1, 1])
    if c[0].button("◀ Anterior", disabled=page <= 1, use_container_width=True,
                   key=f"p_{slot}_{page}"):
        st.session_state["page"] = page - 1; st.rerun()
    if c[1].button("Próxima ▶", disabled=page >= total, use_container_width=True,
                   key=f"n_{slot}_{page}"):
        st.session_state["page"] = page + 1; st.rerun()
    c[2].markdown(f"<div style='text-align:center;padding-top:8px'>"
                  f"Página <b>{page}</b> de <b>{total}</b></div>", unsafe_allow_html=True)
    target = c[3].number_input("Ir", min_value=1, max_value=total, value=page, step=1,
                               label_visibility="collapsed", key=f"j_{slot}_{page}")
    if c[4].button("Ir", use_container_width=True, key=f"jb_{slot}_{page}"):
        st.session_state["page"] = int(target); st.rerun()


def render_detail(gid, sid, title_hint):
    if st.button("← Voltar"):
        for k in ("sel_gid", "sel_sid", "sel_title"): st.session_state.pop(k, None)
        st.rerun()

    info = None
    if gid:
        try: info = fetch_game(gid)
        except requests.RequestException as e: st.error(f"Erro: {e}")

    if not sid and info: sid = (info.get("info") or {}).get("steamAppID")
    steam = fetch_steam(sid) if sid else None

    title = ((steam or {}).get("name")
             or ((info or {}).get("info") or {}).get("title")
             or title_hint or "Jogo")
    st.title(title)

    img = (steam or {}).get("header_image") or ((info or {}).get("info") or {}).get("thumb")
    if img: st.image(img, use_container_width=True)

    st.subheader("📊 Avaliações")
    deals = (info or {}).get("deals") or []
    cheapest = (info or {}).get("cheapestPriceEver") or {}

    cols = st.columns(3)
    meta = (steam or {}).get("metacritic", {}).get("score") if steam else None
    if meta is None:
        scores = [int(d.get("metacriticScore") or 0) for d in deals]
        meta = max(scores) if scores and max(scores) > 0 else None
    cols[0].markdown(metacritic_html(meta), unsafe_allow_html=True)

    spct = stxt = None
    for d in deals:
        if d.get("steamRatingText"):
            spct, stxt = d.get("steamRatingPercent"), d.get("steamRatingText"); break
    cols[1].markdown(steam_html(spct, stxt), unsafe_allow_html=True)

    if cheapest.get("price"):
        cols[2].metric("Menor preço histórico", price(cheapest["price"]).replace("\\", ""))

    if steam:
        st.subheader("📖 Descrição")
        if steam.get("short_description"): st.write(steam["short_description"])
        detailed = steam.get("detailed_description") or steam.get("about_the_game")
        if detailed and detailed != steam.get("short_description"):
            with st.expander("Descrição completa"):
                st.write(html_to_text(detailed))

        st.subheader("ℹ️ Informações")
        l, r = st.columns(2)
        l.markdown(f"**Desenvolvedora(s):** {', '.join(steam.get('developers') or []) or '—'}")
        l.markdown(f"**Editora(s):** {', '.join(steam.get('publishers') or []) or '—'}")
        l.markdown(f"**Lançamento:** {(steam.get('release_date') or {}).get('date') or '—'}")
        r.markdown(f"**Gêneros:** {', '.join(g['description'] for g in (steam.get('genres') or [])) or '—'}")
        if sid: r.markdown(f"**Steam:** [{STEAM_STORE}{sid}]({STEAM_STORE}{sid})")

    if deals:
        st.subheader("💰 Ofertas em todas as lojas")
        slu = {s["storeID"]: s for s in fetch_stores()}
        for d in sorted(deals, key=lambda x: float(x.get("price") or 9999)):
            sn = slu.get(d.get("storeID"), {}).get("storeName", "Loja")
            p, retail = price(d.get("price")), price(d.get("retailPrice"))
            on_sale = float(d.get("price") or 0) < float(d.get("retailPrice") or 0)
            with st.container(border=True):
                c1, c2, c3 = st.columns([2, 1, 1])
                c1.markdown(f"**{sn}**")
                c2.markdown(f"💰 :green[{p}]" if on_sale else f"💰 {p}")
                c3.markdown(f"[**Comprar ↗**]({deal_url(d.get('dealID'))})")

    if steam:
        req = steam.get("pc_requirements")
        if isinstance(req, dict) and (req.get("minimum") or req.get("recommended")):
            st.subheader("🖥️ Requisitos (PC)")
            rc = st.columns(2)
            if req.get("minimum"):
                with rc[0].expander("Mínimo", expanded=True):
                    st.markdown(html_to_text(req["minimum"]))
            if req.get("recommended"):
                with rc[1].expander("Recomendado", expanded=True):
                    st.markdown(html_to_text(req["recommended"]))

        shots = steam.get("screenshots") or []
        if shots:
            st.subheader("📸 Capturas de tela")
            sc = st.columns(3)
            for i, s in enumerate(shots[:9]):
                img = s.get("path_thumbnail") or s.get("path_full")
                if img: sc[i % 3].image(img, use_container_width=True)


def render_catalog():
    st.title("🎮 Catálogo de Jogos")
    rate = fetch_usd_brl()
    st.caption(f"Dados de [CheapShark](https://www.cheapshark.com/api), "
               f"[Steam](https://store.steampowered.com) e cotação de "
               f"[AwesomeAPI](https://docs.awesomeapi.com.br/). "
               f"💱 US\\$ 1 = R\\$ {rate:.2f}".replace(".", ","))

    stores_data = fetch_stores()
    store_opts = {"Todas as lojas": None}
    for s in sorted([x for x in stores_data if x.get("isActive")],
                    key=lambda x: x.get("storeName", "")):
        store_opts[s["storeName"]] = s["storeID"]

    with st.sidebar:
        st.header("Filtros")
        title = st.text_input("🔍 Buscar pelo título", placeholder="Ex: Witcher…")
        store = st.selectbox("Loja", list(store_opts.keys()))
        sort = st.selectbox("Ordenar por", list(SORTS.keys()))
        desc = st.toggle("Ordem decrescente", value=True)
        page_size = st.select_slider("Resultados por página", options=PAGE_SIZES, value=20)

    sig = json.dumps([title, store, sort, desc, page_size])
    if st.session_state.get("sig") != sig:
        st.session_state["sig"] = sig
        st.session_state["page"] = 1
    page = st.session_state.get("page", 1)

    try:
        with st.spinner(f"Carregando página {page}…"):
            deals, total = fetch_deals(title.strip() or None, store_opts[store],
                                       SORTS[sort], desc, page, page_size)
    except requests.RequestException as e:
        st.error(f"Erro: {e}"); return

    render_pagination(page, total, "top")
    if not deals:
        st.warning("Nenhuma oferta encontrada."); return
    st.divider()
    stores = {s["storeID"]: s for s in stores_data}
    for d in deals: render_card(d, stores)
    st.divider()
    render_pagination(page, total, "bottom")


def main():
    st.set_page_config(page_title="Catálogo de Jogos", page_icon="🎮", layout="wide")
    if st.session_state.get("sel_gid") or st.session_state.get("sel_sid"):
        render_detail(st.session_state.get("sel_gid"),
                      st.session_state.get("sel_sid"),
                      st.session_state.get("sel_title"))
    else:
        render_catalog()


if __name__ == "__main__":
    main()
