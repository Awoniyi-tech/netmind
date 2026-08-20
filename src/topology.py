import re
import io
import base64
from typing import Optional

import networkx as nx
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches


NODE_PATTERNS = [
    r"\b(R\d+)\b",
    r"\b(SW\d+)\b",
    r"\b(PC\d+)\b",
    r"\b(Router\s*\d*)\b",
    r"\b(Switch\s*\d*)\b",
    r"\b(Firewall\s*\d*)\b",
    r"\b(Server\s*\d*)\b",
    r"\b(AP\s*\d*)\b",
]

LINK_PATTERN = re.compile(
    r"(\w+[\d]*)\s*(?:--|->|<->|connects? to|linked? to)\s*(\w+[\d]*)",
    re.IGNORECASE,
)

IP_PATTERN = re.compile(
    r"\b(\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}(?:/\d{1,2})?)\b"
)

NODE_COLORS = {
    "R":       "#CF0A2C",
    "SW":      "#1BA0D7",
    "PC":      "#84BD00",
    "Router":  "#CF0A2C",
    "Switch":  "#1BA0D7",
    "Firewall":"#FF6600",
    "Server":  "#6366F1",
    "AP":      "#F59E0B",
    "default": "#6B7280",
}


def _node_color(label: str) -> str:
    for prefix, color in NODE_COLORS.items():
        if label.upper().startswith(prefix.upper()):
            return color
    return NODE_COLORS["default"]


def _node_shape(label: str) -> str:
    label_up = label.upper()
    if label_up.startswith("R"):   return "o"
    if label_up.startswith("SW"):  return "s"
    if label_up.startswith("FW"):  return "D"
    return "o"


def detect_topology(text: str) -> bool:
    node_hits = sum(
        len(re.findall(p, text, re.IGNORECASE))
        for p in NODE_PATTERNS
    )
    link_hits = len(LINK_PATTERN.findall(text))
    return node_hits >= 2 or link_hits >= 1


def extract_graph(text: str) -> nx.Graph:
    G = nx.Graph()

    for pattern in NODE_PATTERNS:
        for match in re.finditer(pattern, text, re.IGNORECASE):
            node = match.group(1).strip()
            if node not in G:
                G.add_node(node, color=_node_color(node))

    for match in LINK_PATTERN.finditer(text):
        src, dst = match.group(1).strip(), match.group(2).strip()
        if src and dst and src != dst:
            if src not in G:
                G.add_node(src, color=_node_color(src))
            if dst not in G:
                G.add_node(dst, color=_node_color(dst))
            G.add_edge(src, dst)

    return G


def render_topology(text: str, title: str = "Network Topology") -> Optional[str]:
    if not detect_topology(text):
        return None

    G = extract_graph(text)
    if len(G.nodes) < 2:
        return None

    fig, ax = plt.subplots(figsize=(10, 7))
    fig.patch.set_facecolor("#0F172A")
    ax.set_facecolor("#0F172A")

    if len(G.nodes) <= 6:
        pos = nx.spring_layout(G, seed=42, k=2.5)
    else:
        pos = nx.kamada_kawai_layout(G)

    colors = [G.nodes[n].get("color", NODE_COLORS["default"]) for n in G.nodes]

    nx.draw_networkx_edges(
        G, pos, ax=ax,
        edge_color="#475569",
        width=2,
        alpha=0.8,
    )

    nx.draw_networkx_nodes(
        G, pos, ax=ax,
        node_color=colors,
        node_size=1200,
        alpha=0.95,
    )

    nx.draw_networkx_labels(
        G, pos, ax=ax,
        font_color="white",
        font_size=9,
        font_weight="bold",
    )

    ax.set_title(title, color="white", fontsize=13, fontweight="bold", pad=15)
    ax.axis("off")

    legend_items = []
    seen = set()
    for n in G.nodes:
        c = G.nodes[n].get("color", NODE_COLORS["default"])
        label = _type_label(n)
        if label not in seen:
            seen.add(label)
            legend_items.append(mpatches.Patch(color=c, label=label))

    if legend_items:
        ax.legend(
            handles=legend_items,
            loc="lower right",
            facecolor="#1E293B",
            labelcolor="white",
            fontsize=8,
            framealpha=0.8,
        )

    plt.tight_layout()
    buf = io.BytesIO()
    plt.savefig(buf, format="png", dpi=120, bbox_inches="tight",
                facecolor=fig.get_facecolor())
    plt.close(fig)
    buf.seek(0)
    return base64.b64encode(buf.read()).decode("utf-8")


def _type_label(node: str) -> str:
    n = node.upper()
    if n.startswith("R"):       return "Router"
    if n.startswith("SW"):      return "Switch"
    if n.startswith("PC"):      return "PC / Host"
    if n.startswith("FW"):      return "Firewall"
    if n.startswith("SERVER"):  return "Server"
    if n.startswith("AP"):      return "Access Point"
    return "Device"
