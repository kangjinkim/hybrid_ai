import matplotlib.pyplot as plt
from collections import defaultdict

def plot_resources(ax, rtype, schedule, preds, request, title):
    """
    Plots a detailed resource usage chart for a single resource.
    Adapted from logic in `hai_ext/visualizer/cell_test.py`.
    """
    resource_limit = preds['limits'][rtype]
    starts = schedule['starts']
    durs = schedule['durs']
    rsreqs = schedule['rsreqs']
    
    max_time = 0
    if starts:
        max_time = max(st + durs.get(t, 0) for t, st in starts.items())

    xticks = range(max_time + 1)
    yticks = range(resource_limit + 1)
    
    occupied_cells = defaultdict(dict)

    # Get tasks that use this resource, sorted by start time
    rtask_list = sorted(
        [(starts[task], task) for task, resources in rsreqs.items() if rtype in resources and task in starts],
        key=lambda x: x[0]
    )

    tasks_rtyped = {} # Stores [start_step, start_index_on_y_axis]
    for start_step, task in rtask_list:
        res_amount = rsreqs[task][rtype]
        
        # Find the lowest available vertical slot ('start_index') for the task's rectangle
        start_index = 0
        while True:
            is_slot_free = True
            for i in range(start_step, start_step + durs[task]):
                for j in range(start_index, start_index + res_amount):
                    if j in occupied_cells[i]:
                        is_slot_free = False
                        start_index = j + 1 # Jump to the next possible slot
                        break
                if not is_slot_free:
                    break
            
            if is_slot_free:
                break
        
        tasks_rtyped[task] = [start_step, start_index]

        # Mark cells as occupied
        for i in range(start_step, start_step + durs[task]):
            for j in range(start_index, start_index + res_amount):
                occupied_cells[i][j] = task

    # Draw the rectangles for each task
    colors = plt.cm.get_cmap('Paired', 12)
    for rtask, (sstep, sidx) in tasks_rtyped.items():
        res_amount = rsreqs[rtask][rtype]
        
        # Highlighting logic
        is_target_task = (request and rtask == request.task)
        
        edge_color = 'red' if is_target_task else 'brown'
        line_width = 2.0 if is_target_task else 1.0
        face_color = colors(rtask % 12)
        
        # Special highlight for the specific resource being changed in a resource request
        if is_target_task and request.rtype == 'resource_req' and rtype == request.required_resource:
            face_color = 'lightcoral'

        ax.add_patch(
            plt.Rectangle((sstep, sidx),
                          durs[rtask],
                          res_amount,
                          edgecolor=edge_color,
                          facecolor=face_color,
                          linewidth=line_width,
                          alpha=0.7
                         )
        )
        ax.text(
            sstep + durs[rtask] / 2,
            sidx + res_amount / 2,
            f'{rtask}',
            fontsize=9,
            color='black',
            va='center',
            ha='center'
        )

    ax.set_title(title)
    ax.set_xlim(-0.5, max_time + 0.5)
    ax.set_ylim(-0.5, resource_limit + 0.5)
    ax.hlines(
        y=resource_limit, xmin=0, xmax=max_time, linewidth=1.5, color='r',
        linestyle='--'
    )
    ax.set_xticks(xticks)
    ax.set_yticks(yticks)
    ax.grid(True)

def plot_schedule_comparison(schedules, preds, request, title, output_file=None):
    """
    Plots a comparison of schedules in a TRANSPOSED Side-by-Side layout.
    
    Layout Structure:
    Col 0: Schedule A (Baseline) | Col 1: Schedule B (Rescheduled)
    --------------------------------------------------------------
    Row 0: Gantt Chart A | Gantt Chart B
    Row 1: Resource 1 Chart A | Resource 1 Chart B
    Row 2: Resource 2 Chart A | Resource 2 Chart B
   ...
    """
    num_schedules = len(schedules)
    if num_schedules == 0:
        return

    resource_ids = sorted(preds['limits'].keys())
    num_resources = len(resource_ids)
    
    # --- TRANSPOSE LOGIC ---
    # Rows = Plot Types (1 Gantt + N Resources)
    # Cols = Schedules (side-by-side)
    num_rows = 1 + num_resources
    num_cols = num_schedules
    
    # Adjust figsize: Wider to accommodate horizontal comparison
    fig, axes = plt.subplots(num_rows, num_cols, 
                             figsize=(8 * num_cols, 3 * num_rows), 
                             squeeze=False)

    # Determine Global Max Time for synchronized X-axes
    max_time = 0
    all_tasks = set()
    for schedule in schedules:
        all_tasks.update(schedule['starts'].keys())
        if schedule['starts']:
            current_max_time = max(st + schedule['durs'].get(t, 0) for t, st in schedule['starts'].items())
            if current_max_time > max_time:
                max_time = current_max_time
    
    sorted_tasks = sorted(list(all_tasks))
    colors = plt.cm.get_cmap('Paired', 12)

    # --- MAIN PLOTTING LOOP ---
    for i, schedule in enumerate(schedules):
        # i is the COLUMN index (Schedule index)
        
        # 1. Plot Gantt Chart (Always Row 0)
        ax_gantt = axes[0, i] 
        ax_gantt.set_title(f"Gantt Chart: {schedule['name']}")
        
        # Configure Gantt Axis
        if sorted_tasks:
            ax_gantt.set_yticks(range(len(sorted_tasks)))
            ax_gantt.set_yticklabels([f'Task {t}' for t in sorted_tasks])
            ax_gantt.set_ylim(-0.5, len(sorted_tasks) - 0.5)
            ax_gantt.set_xlim(0, max_time * 1.05 if max_time > 0 else 10)
            ax_gantt.set_xlabel('Time')
            ax_gantt.grid(True, which='both', axis='x', linestyle='--', linewidth=0.5)

        # Draw Gantt Bars
        for k, task_id in enumerate(sorted_tasks):
            if task_id in schedule['starts']:
                start = schedule['starts'][task_id]
                duration = schedule['durs'].get(task_id, 1)
                
                # Highlight Target Task
                is_target_task = (request and task_id == request.task)
                face_color = 'red' if is_target_task else colors(task_id % 12)
                
                ax_gantt.broken_barh([(start, duration)], (k - 0.4, 0.8), facecolors=(face_color,))

        # Draw Precedence Arrows (Preserving original logic)
        psrels = schedule.get('psrels', [])
        starts = schedule['starts']
        durs = schedule['durs']
        
        for pred, succ in psrels:
            if pred in starts and succ in starts:
                try:
                    pred_y_idx = sorted_tasks.index(pred)
                    succ_y_idx = sorted_tasks.index(succ)
                except ValueError:
                    continue

                start_x = starts[pred] + durs.get(pred, 1)
                end_x = starts[succ]

                ax_gantt.annotate("",
                    xy=(end_x, succ_y_idx), xycoords='data',
                    xytext=(start_x, pred_y_idx), textcoords='data',
                    arrowprops=dict(arrowstyle="->", color="gray", shrinkA=5, shrinkB=5,
                                    patchA=None, patchB=None, connectionstyle="arc3,rad=0.2"))

        # 2. Plot Resource Charts (Rows 1 to N)
        for j, res_id in enumerate(resource_ids):
            # Row index = j + 1 (Offset for Gantt)
            ax_res = axes[j + 1, i]
            
            # Use existing plot_resources function
            plot_resources(ax_res, res_id, schedule, preds, request, 
                           f"Resource {res_id} ({schedule['name']})")
            
            # Aesthetic Cleanup: Remove Y-labels for right-hand column to reduce clutter
            if i > 0:
                ax_res.set_ylabel("")
                ax_res.set_yticklabels([])

    fig.suptitle(title, fontsize=16)
    fig.tight_layout(rect=[0, 0.03, 1, 0.95])

    if output_file:
        plt.savefig(output_file)
        print(f"Saved visualization to {output_file}")
    else:
        plt.show()
    plt.close(fig)