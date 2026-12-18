"""Print-scale figures for a single 86 mm journal column."""
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle
from verify import ROOT, pairs, read, second

plt.rcParams.update({"font.family":"DejaVu Serif", "font.size":8, "axes.linewidth":.6,
                     "xtick.major.width":.6, "ytick.major.width":.6, "lines.linewidth":.8})
ink, accent = "#172533", "#a13922"


def chronology():
    records = [g["T"] for g in pairs(read("descent"), "main")
               if g["T"]["geometry"]=="G4" and g["T"]["rail_hit"] and not g["Q"]["rail_hit"]]
    records.sort(key=lambda r: float(r["rail_t"]) - second(r))
    fig,ax = plt.subplots(figsize=(3.42,2.58))
    fig.subplots_adjust(left=.23, bottom=.18, right=.96, top=.815)
    labels = []
    for i,r in enumerate(records):
        a,b = [round(1000*(float(r[k])-second(r))) for k in ("rail_t","transfer_t")]
        end = round(1000*(float(r["deadline_s"])-1.-second(r)))
        # A filled circle flags a contact missed by the two separate checks.
        missed = r["valid"] and r["passed"] and r["success"]
        ax.hlines(i,0,end,color="#929fa6",lw=.75)
        ax.plot(end,i,"|",ms=6,color=ink,label="Начало выдержки" if not i else None)
        ax.plot(a,i,"o",ms=4.2,mfc=accent if missed else "white",mec=accent,mew=1)
        ax.plot(b,i,"s",ms=3.8,mfc="white",mec=ink,mew=.9,label="Передача веса" if not i else None)
        tilt = {"level":"0","plus":"+3","minus":"−3"}[r["label"].split("-")[0]]
        labels.append(f'{int(r["block"]):02d}, {tilt}°')
    ax.set_yticks(range(len(labels)),labels)
    ax.plot([],[],"o",ms=4.2,mfc="white",mec=accent,label="Касание, отказ")
    ax.plot([],[],"o",ms=4.2,color=accent,label="Касание, ложный зачёт")
    ax.set(xlim=(0,370),ylim=(len(records)-.4,-.6),xticks=range(0,351,50))
    ax.set_xlabel("Время после второй реакции, мс",labelpad=3)
    ax.grid(axis="x",lw=.4,color="#c2c7ca")
    ax.set_axisbelow(True)
    ax.tick_params(axis="y",length=0,pad=4)
    ax.tick_params(axis="x",length=2,pad=2)
    ax.spines[["right","top"]].set_visible(False)
    fig.legend(frameon=False,ncol=2,loc="upper center",fontsize=7.5,handlelength=1,
               handletextpad=.35,columnspacing=1.2,borderaxespad=.12)
    fig.savefig(ROOT/"contacts.png",dpi=420)


def diagram():
    fig,ax = plt.subplots(figsize=(3.42,2.0))
    fig.subplots_adjust(left=.005,right=.995,top=.99,bottom=.01)
    ax.set_aspect("equal")
    ax.axis("off")
    def box(x,y,w,h,fill):
        ax.add_patch(Rectangle((x,y),w,h,lw=.8,fc=fill,ec=ink))
    for x,h in ((0,50),(160,150)):
        box(x-62,-14,124,14,"#d4d7da")
        for u in (-62,50):
            box(x+u,0,12,60,"#d4d7da")
        box(x-30,18,60,20,"#c6dce6")
        if h>50:
            box(x-23,38,46,h-50,"#e8f0f3")
        box(x-30,h-12,60,60,"#c6dce6")
        ax.plot([x,x],[18,h+58],color=ink,ls="-.",lw=.55)
        ax.plot(x,h+18,"o",color=ink,ms=2.8)
        ax.text(x-6,h+23,"$C$",ha="right")
        ax.plot([x+3,x+74],[h+18]*2,color=ink,lw=.45)
        ax.plot([x+31,x+74],[18]*2,color=ink,lw=.45)
        ax.annotate("",xy=(x+69,h+18),xytext=(x+69,18),arrowprops=dict(arrowstyle="<->",color=ink,lw=.55,shrinkA=0,shrinkB=0))
        ax.text(x+78,h/2+18,"$H$",ha="left",va="center")
    ax.annotate("",xy=(-30,33),xytext=(-50,33),arrowprops=dict(arrowstyle="<->",color=ink,lw=.55,shrinkA=0,shrinkB=0,mutation_scale=5))
    ax.text(-40,43,"$d$",ha="center")
    ax.set(xlim=(-68,260),ylim=(-19,211))
    fig.savefig(ROOT/"supports.png",dpi=420)


def rocking():
    rows = read("roll")
    fig, axes = plt.subplots(2, 1, figsize=(3.42, 2.45))
    fig.subplots_adjust(left=.146, bottom=.185, right=.955, top=.855, hspace=.66)
    for j, (axis, geom, limit, height) in enumerate(zip(axes, ("G0","G4"), (100,1000), (50,150))):
        for engine, name, color, style in (("mujoco","MuJoCo",ink,"-"), ("isaac","Isaac Sim",accent,"--")):
            subset = [r for r in rows if r["engine"] == engine and r["geometry"] == geom]
            axis.plot([int(r["time_ms"]) for r in subset], [float(r["angle_deg"]) for r in subset],
                      color=color, ls=style, label=name if j==0 else None, lw=1.05)
        axis.set(xlim=(0,limit), ylim=(-1.05,1.05), yticks=(-1,0,1), xticks=range(0,limit+1,limit//5))
        axis.spines[["right","top"]].set_visible(False)
        axis.text(.96,.75,f"$H={height}$ мм",ha="right",va="center",transform=axis.transAxes)
        axis.set_ylabel("Крен, °",labelpad=.1)
        axis.tick_params(length=2.2,pad=1)
        axis.grid(lw=.4,color="#c2c7ca")
    axes[-1].set_xlabel("Время, мс", labelpad=1.5)
    fig.legend(frameon=False, loc="upper center", ncol=2, fontsize=8, borderaxespad=.15)
    fig.savefig(ROOT/"rock.png",dpi=420)


if __name__=="__main__":
    chronology()
    diagram()
    rocking()
