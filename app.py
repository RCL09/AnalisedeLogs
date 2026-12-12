import streamlit as st
import pandas as pd
import plotly.express as px

st.set_page_config(
    page_title="E-commerce Observability",
    page_icon="📊",
    layout="wide",
)

# ----------------------------- CARREGAMENTO -----------------------------
@st.cache_data(show_spinner="Carregando logs...")
def load_data(src) -> pd.DataFrame:
    df = pd.read_csv(src)
    df["timestamp"]   = pd.to_datetime(df["timestamp"], errors="coerce")
    df = df.dropna(subset=["timestamp"])
    df["country"]     = df["country"].fillna("Unknown")
    df["event"]       = df["event"].fillna("Unknown")
    df["route"]       = df["route"].fillna("Unknown")
    df["user_agent"]  = df["user_agent"].fillna("Unknown")
    df["order_value"] = pd.to_numeric(df["order_value"], errors="coerce").fillna(0.0)
    df["duration_ms"] = pd.to_numeric(df["duration_ms"], errors="coerce").fillna(0)
    df["status"]      = pd.to_numeric(df["status"], errors="coerce").fillna(0).astype(int)
    df["agent_type"]  = df["user_agent"].map(_classify_agent)
    return df

def _classify_agent(ua: str) -> str:
    ua = str(ua).lower()
    if "sqlmap" in ua:            return "🕵️ SQLMap"
    if "python-requests" in ua:   return "🤖 Bot (python-requests)"
    if "ecommerceapp" in ua:      return "📱 App Mobile"
    if "mozilla" in ua:           return "💻 Navegador Desktop"
    return "❔ Outro"

# ----------------------------- SIDEBAR -----------------------------
st.sidebar.header("📁 Dados")
uploaded = st.sidebar.file_uploader("Upload CSV (opcional)", type="csv")
try:
    df = load_data(uploaded if uploaded else "ecommerce_ds_4fefe69558fc.csv")
except FileNotFoundError:
    st.error("Arquivo `ecommerce_ds_4fefe69558fc.csv` não encontrado. Faça upload pela barra lateral.")
    st.stop()

st.sidebar.header("🔎 Filtros")

min_d, max_d = df["timestamp"].min().date(), df["timestamp"].max().date()
dr = st.sidebar.date_input("Intervalo", value=(min_d, max_d), min_value=min_d, max_value=max_d)

levels    = st.sidebar.multiselect("Nível",   sorted(df["level"].unique()),   sorted(df["level"].unique()))
services  = st.sidebar.multiselect("Serviço", sorted(df["service"].unique()), sorted(df["service"].unique()))
countries = st.sidebar.multiselect("País",    sorted(df["country"].unique()), sorted(df["country"].unique()))
events    = st.sidebar.multiselect("Evento",  sorted(df["event"].unique()),   sorted(df["event"].unique()))
agents    = st.sidebar.multiselect("Cliente", sorted(df["agent_type"].unique()), sorted(df["agent_type"].unique()))
search_route = st.sidebar.text_input("Buscar rota (contém)")

# ----------------------------- APLICA FILTROS -----------------------------
mask = (
    df["level"].isin(levels)
    & df["service"].isin(services)
    & df["country"].isin(countries)
    & df["event"].isin(events)
    & df["agent_type"].isin(agents)
)
if isinstance(dr, tuple) and len(dr) == 2:
    mask &= df["timestamp"].dt.date.between(dr[0], dr[1])
if search_route:
    mask &= df["route"].str.contains(search_route, case=False, na=False)

fdf = df[mask].copy()
purchases = fdf[fdf["event"] == "purchase_completed"]

# ----------------------------- HEADER + KPIs -----------------------------
st.title("📊 E-commerce Observability Dashboard")
st.caption(
    f"{len(fdf):,} logs filtrados de {len(df):,} totais · "
    f"{fdf['timestamp'].min()} → {fdf['timestamp'].max()}"
)

c1, c2, c3, c4, c5, c6 = st.columns(6)
c1.metric("Total de Logs",  f"{len(fdf):,}")
c2.metric("Receita",        f"R$ {purchases['order_value'].sum():,.2f}")
c3.metric("Pedidos",        f"{purchases['order_id'].nunique():,}")
c4.metric("Warnings",       f"{(fdf['level']=='WARN').sum():,}")
c5.metric("Erros",          f"{(fdf['level']=='ERROR').sum():,}")
c6.metric("Latência média", f"{fdf['duration_ms'].mean():.0f} ms")

st.divider()

tab_overview, tab_sec, tab_biz, tab_perf, tab_logs = st.tabs(
    ["📈 Visão Geral", "🛡️ Segurança", "💰 Negócio", "⚡ Performance", "📝 Logs"]
)

# ============================= OVERVIEW =============================
with tab_overview:
    tmp = fdf.assign(minute=fdf["timestamp"].dt.floor("min"))
    ts = tmp.groupby(["minute", "level"]).size().reset_index(name="count")
    fig = px.line(
        ts, x="minute", y="count", color="level", markers=True,
        title="Volume de logs por minuto e nível",
        color_discrete_map={"INFO": "#2ca02c", "WARN": "#ff7f0e", "ERROR": "#d62728"},
    )
    st.plotly_chart(fig, use_container_width=True)

    c1, c2 = st.columns(2)
    with c1:
        svc = fdf["service"].value_counts().reset_index()
        svc.columns = ["service", "count"]
        st.plotly_chart(
            px.bar(svc, x="count", y="service", orientation="h",
                   title="Logs por serviço", color="count",
                   color_continuous_scale="Blues"),
            use_container_width=True,
        )
    with c2:
        evt = fdf["event"].value_counts().reset_index()
        evt.columns = ["event", "count"]
        st.plotly_chart(
            px.bar(evt, x="count", y="event", orientation="h",
                   title="Top eventos", color="count",
                   color_continuous_scale="Viridis"),
            use_container_width=True,
        )

    c1, c2 = st.columns(2)
    with c1:
        country = fdf["country"].value_counts().reset_index()
        country.columns = ["country", "count"]
        st.plotly_chart(
            px.pie(country, names="country", values="count", title="Distribuição geográfica"),
            use_container_width=True,
        )
    with c2:
        ag = fdf["agent_type"].value_counts().reset_index()
        ag.columns = ["agent", "count"]
        st.plotly_chart(
            px.pie(ag, names="agent", values="count", title="Tipos de cliente"),
            use_container_width=True,
        )

# ============================= SEGURANÇA =============================
with tab_sec:
    sec = fdf[fdf["event"].isin(
        ["request_blocked", "authentication_failed", "rate_limit_exceeded"]
    )]
    k1, k2, k3 = st.columns(3)
    k1.metric("🚫 Bloqueios WAF",     f"{(sec['event']=='request_blocked').sum():,}")
    k2.metric("🔑 Falhas de login",    f"{(sec['event']=='authentication_failed').sum():,}")
    k3.metric("⏱️ Rate-limit hits",    f"{(sec['event']=='rate_limit_exceeded').sum():,}")

    c1, c2 = st.columns(2)
    with c1:
        evt = sec["event"].value_counts().reset_index()
        evt.columns = ["event", "count"]
        st.plotly_chart(
            px.pie(evt, names="event", values="count", title="Eventos de segurança",
                   color_discrete_sequence=px.colors.sequential.Reds_r),
            use_container_width=True,
        )
    with c2:
        byc = sec.groupby("country").size().reset_index(name="count").sort_values("count", ascending=False)
        st.plotly_chart(
            px.bar(byc, x="country", y="count", title="Origem das ameaças",
                   color="count", color_continuous_scale="Reds"),
            use_container_width=True,
        )

    st.subheader("🔴 Top IPs suspeitos")
    if len(sec):
        ip_stats = (
            sec.groupby("client_ip")
            .agg(tentativas=("event", "count"),
                 eventos=("event", lambda x: ", ".join(sorted(x.unique()))),
                 paises=("country", lambda x: ", ".join(sorted(x.unique()))))
            .sort_values("tentativas", ascending=False).head(20)
        )
        st.dataframe(ip_stats, use_container_width=True)

    st.subheader("🎯 Rotas mais atacadas")
    if len(sec):
        r = sec.groupby("route").size().reset_index(name="count").sort_values("count", ascending=False).head(15)
        st.plotly_chart(
            px.bar(r, x="count", y="route", orientation="h", title="Rotas mais atacadas"),
            use_container_width=True,
        )

# ============================= NEGÓCIO =============================
with tab_biz:
    funnel_evts = ["checkout_received", "checkout_started",
                   "stock_reserved", "payment_authorized", "purchase_completed"]
    labels = {
        "checkout_received": "1. Checkout recebido",
        "checkout_started":  "2. Checkout iniciado",
        "stock_reserved":    "3. Estoque reservado",
        "payment_authorized":"4. Pagamento autorizado",
        "purchase_completed":"5. Compra concluída",
    }
    counts = fdf["event"].value_counts()
    funnel_df = pd.DataFrame({
        "etapa": [labels[e] for e in funnel_evts],
        "qtd":   [counts.get(e, 0) for e in funnel_evts],
    })

    c1, c2 = st.columns([1.2, 1])
    with c1:
        st.plotly_chart(
            px.funnel(funnel_df, x="qtd", y="etapa", title="Funil de compra"),
            use_container_width=True,
        )
    with c2:
        recv = counts.get("checkout_received", 0)
        done = counts.get("purchase_completed", 0)
        conv = (done / recv * 100) if recv else 0
        st.metric("Conversão checkout → compra", f"{conv:.1f}%")
        st.metric("Ticket médio",
                  f"R$ {purchases['order_value'].mean():.2f}" if len(purchases) else "R$ 0,00")
        st.metric("Receita total", f"R$ {purchases['order_value'].sum():,.2f}")

    if len(purchases):
        pt = purchases.assign(minute=purchases["timestamp"].dt.floor("min"))
        rev = pt.groupby("minute")["order_value"].sum().reset_index()
        st.plotly_chart(
            px.area(rev, x="minute", y="order_value", title="Receita por minuto"),
            use_container_width=True,
        )

    st.subheader("❌ Falhas de checkout")
    fails = fdf[fdf["event"].isin(
        ["checkout_rejected", "checkout_payment_failed", "insufficient_stock", "circuit_breaker_open"]
    )]
    if len(fails):
        st.dataframe(
            fails[["timestamp", "user_id", "order_id", "event", "status", "duration_ms"]],
            use_container_width=True,
        )
    else:
        st.info("Nenhuma falha no período filtrado.")

# ============================= PERFORMANCE =============================
with tab_perf:
    c1, c2 = st.columns(2)
    with c1:
        stc = fdf["status"].astype(str).value_counts().reset_index()
        stc.columns = ["status", "count"]
        st.plotly_chart(
            px.bar(stc, x="status", y="count", title="HTTP Status codes", color="status"),
            use_container_width=True,
        )
    with c2:
        p95 = (fdf.groupby("service")["duration_ms"]
                 .agg(p95=lambda s: s.quantile(0.95))
                 .reset_index().sort_values("p95", ascending=False))
        st.plotly_chart(
            px.bar(p95, x="service", y="p95", title="Latência P95 por serviço",
                   color="p95", color_continuous_scale="Oranges"),
            use_container_width=True,
        )

    st.plotly_chart(
        px.box(fdf, x="service", y="duration_ms", color="service",
               title="Distribuição de latência por serviço"),
        use_container_width=True,
    )

    st.subheader("🐢 Requisições mais lentas")
    st.dataframe(
        fdf.nlargest(15, "duration_ms")[
            ["timestamp", "service", "route", "method", "status", "duration_ms", "user_id"]
        ],
        use_container_width=True,
    )

    # rastreamento end-to-end de um trace
    st.subheader("🔗 Rastrear um `trace_id`")
    traces = fdf["trace_id"].dropna().unique()
    if len(traces):
        tid = st.selectbox("Escolha um trace_id", sorted(traces))
        trace_df = fdf[fdf["trace_id"] == tid].sort_values("timestamp")
        st.dataframe(
            trace_df[["timestamp", "service", "method", "route", "status",
                      "duration_ms", "event", "span_id", "parent_span_id"]],
            use_container_width=True,
        )

# ============================= LOGS =============================
with tab_logs:
    st.subheader(f"📝 {len(fdf):,} logs filtrados")
    cols = ["timestamp", "level", "service", "country", "agent_type", "method",
            "route", "status", "duration_ms", "event", "user_id",
            "order_id", "order_value", "trace_id"]
    st.dataframe(fdf[cols], use_container_width=True, height=550)
    st.download_button(
        "⬇️ Baixar CSV filtrado",
        fdf.to_csv(index=False).encode("utf-8"),
        "logs_filtrados.csv",
        "text/csv",
    )