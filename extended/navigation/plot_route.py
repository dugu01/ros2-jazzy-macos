"""Plot the measured route and initial NavFn path from one successful run."""
import json
from pathlib import Path
import sys

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle
from matplotlib.ticker import MultipleLocator


def plot(folder):
    trace = json.loads((folder / 'trajectory.json').read_text())
    result = json.loads((folder / 'result.json').read_text())
    fig, ax = plt.subplots(figsize=(10, 5.8), dpi=150)
    fig.patch.set_facecolor('#f6f8fa')
    fig.subplots_adjust(top=.78, bottom=.19, left=.1, right=.94)
    ax.set_facecolor('#ffffff')
    ax.grid(color='#e4e9ec', linewidth=.7)
    ax.set_axisbelow(True)
    ax.spines[:].set_visible(False)
    ax.set_aspect('equal', adjustable='box')
    ax.set_xlim(-.25, 2.1)
    if 'box' in result:
        ys = [p[1] for key in ['actual', 'first_plan'] for p in trace[key]]
        ax.set_ylim(min(ys) - .21, max(ys) + .21)
        x, y, w, h = result['box']
        ax.add_patch(Rectangle((x - w / 2, y - h / 2), w, h,
                               facecolor='#993f26', zorder=3))
        ax.annotate('Barrier', (x, y + h / 2), xytext=(0, 8), textcoords='offset points',
                    ha='center', color='#993f26', weight='bold')
    else:
        ax.set_ylim(-.27, .74)
    for axis in (ax.xaxis, ax.yaxis):
        axis.set_major_locator(MultipleLocator(.25))
    ax.tick_params(colors='#456174', length=0, pad=7, labelsize=9)
    ax.set_xlabel('x (m)', color='#456174')
    ax.set_ylabel('y (m)', color='#456174')
    ax.axvspan(1.95, 2.05, color='#94a9b5')
    ax.text(1.88, .23, 'Lab wall', rotation=90, ha='center', va='center', color='#486575')
    for key, label, color, style, lw in [
            ('actual', 'Gazebo ground truth', '#006d6a', '-', 4.5),
            ('first_plan', 'Initial NavFn path', '#ed912f', '--', 2.1)]:
        x, y = zip(*(p[:2] for p in trace[key]))
        ax.plot(x, y, color=color, ls=style, lw=lw, label=label)
    for label, xy, offset in [('A   Start', result['start'], (-22, -20) if 'box' in result else (-12, 16)),
                              ('B   Goal', result['goal'], (8, -20) if 'box' in result else (8, 10)),
                              ('Stop', result['final_truth'], (10, 8) if 'box' in result else (8, -22))]:
        ax.scatter(*xy[:2], s=70, facecolor='white' if label.startswith('B') else '#122f48',
                   edgecolor='#122f48', linewidths=1.5, zorder=4)
        ax.annotate(label, xy[:2], xytext=offset, textcoords='offset points', weight='bold',
                    color='#122f48', size=10)
    title = 'Autonomous detour' if 'box' in result else 'Autonomous arrival'
    if result['mode'] == 'cancel':
        title = 'Goal cancellation'
    fig.text(.1, .9, 'Scout   /   ' + title, size=20, weight='bold', color='#122f48')
    fig.text(.1, .838, f"Nav2 on Gazebo Harmonic     •     {result['final_error_m']*100:.1f} cm from goal"
             f"     •     {result['elapsed_sim_s']:.1f} s including stop check", color='#456174')
    fig.legend(loc='lower center', bbox_to_anchor=(.5,.018), ncol=2, frameon=False)
    fig.savefig(folder / 'route.png')
    plt.close(fig)


if __name__ == '__main__':
    plot(Path(sys.argv[1]))
