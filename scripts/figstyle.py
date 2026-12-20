"""보고서 그림의 공통 스타일.

그림은 흰 배경의 정적 이미지(PNG)로 문서에 들어간다. 따라서 밝은 모드 한 가지만
쓰고, 축과 직접 라벨이 표 보기를 대신한다.

색은 역할에 따라 고른다.
  범주형  정해진 순서대로 쓴다. 돌려 쓰지 않는다.
  순차형  파랑 한 가지 색조의 밝기 변화만 쓴다.
  상태색  통과/탈락 같은 상태에만 쓰고 계열 색으로 재사용하지 않는다.
축이 두 개인 그래프(이중 y축)는 쓰지 않는다. 척도가 다르면 그림을 나눈다.
"""
import os
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIGDIR = os.path.join(HERE, "figures")
os.makedirs(FIGDIR, exist_ok=True)

# 범주형 색: 정해진 순서로만 쓴다
SERIES = ["#257de0", "#f47230", "#00b894", "#f2a600",
          "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"]
# 순차형(파랑 한 색조)
SEQ = ["#cce3fd", "#9dc8f7", "#6aabf1", "#338ced", "#2370cd", "#1757ac", "#0e3d7e"]
# 상태색: 계열 색으로 쓰지 않는다
STATUS = {"good": "#0aac23", "warning": "#fbb315",
          "serious": "#f18a59", "critical": "#dc3c3d"}

INK = "#191919"
INK2 = "#666666"
GRID = "#e7e7e7"
AXIS = "#c2c2c2"
SURFACE = "#ffffff"


def _korean_font():
    names = {f.name for f in font_manager.fontManager.ttflist}
    for cand in ("Malgun Gothic", "NanumGothic", "Gulim", "Dotum"):
        if cand in names:
            return cand
    return "DejaVu Sans"


def apply():
    plt.rcParams.update({
        "font.family": _korean_font(),
        "axes.unicode_minus": False,
        "figure.facecolor": SURFACE,
        "axes.facecolor": SURFACE,
        "savefig.facecolor": SURFACE,
        "savefig.dpi": 200,
        "savefig.bbox": "tight",
        "figure.dpi": 110,
        # 그림은 Word에서 본문 폭보다 좁게 들어간다. 그만큼 글씨가 작아지므로
        # 원본에서 미리 키워 둔다. 12 cm로 넣으면 축척이 0.5~0.6배가 되는데,
        # 아래 크기면 종이 위에서 8~9 pt로 읽힌다.
        "font.size": 13,
        "axes.titlesize": 16,
        "axes.titleweight": "bold",
        "axes.titlelocation": "left",
        "axes.labelsize": 15,
        "axes.labelcolor": INK2,
        "axes.edgecolor": AXIS,
        "axes.linewidth": 0.8,
        "axes.grid": True,
        "axes.axisbelow": True,
        "grid.color": GRID,
        "grid.linewidth": 0.8,
        "xtick.color": INK2,
        "ytick.color": INK2,
        "xtick.labelsize": 11,
        "ytick.labelsize": 14,
        "xtick.direction": "out",
        "ytick.direction": "out",
        "legend.frameon": False,
        "legend.fontsize": 12,
        "lines.linewidth": 2.0,
        "lines.markersize": 5,
        "text.color": INK,
    })


def tidy(ax, grid_axis="y"):
    """격자와 축을 뒤로 물린다. 데이터가 먼저 보여야 한다."""
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color(AXIS)
    ax.grid(axis=grid_axis, color=GRID, linewidth=0.8)
    if grid_axis == "y":
        ax.grid(axis="x", visible=False)
    elif grid_axis == "x":
        ax.grid(axis="y", visible=False)
    return ax


def save(fig, name, caption=""):
    path = os.path.join(FIGDIR, name)
    fig.savefig(path)
    plt.close(fig)
    print(f"  저장 {name}" + (f"  — {caption}" if caption else ""))
    return path
