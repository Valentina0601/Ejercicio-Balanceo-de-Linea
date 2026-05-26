from flask import Flask, render_template, request, jsonify

app = Flask(__name__)

# ──────────────────────────────────────────────
#  RPW HELPERS
# ──────────────────────────────────────────────

def build_successors(tasks, predecessors):
    """Invert the predecessor map into a successor map."""
    succ = {t: [] for t in tasks}
    for task in tasks:
        for pred in predecessors.get(task, []):
            if pred in succ:
                succ[pred].append(task)
    return succ


def all_successors(task_id, succ_map):
    """BFS: returns the set of every downstream task (direct + indirect)."""
    visited = set()
    queue = list(succ_map.get(task_id, []))
    while queue:
        cur = queue.pop(0)
        if cur not in visited:
            visited.add(cur)
            queue.extend(succ_map.get(cur, []))
    return visited


def compute_rpw(tasks, times, predecessors):
    """
    Ranked Positional Weight:
        RPW(i) = t(i) + Σ t(j)  for all j downstream of i
    """
    succ_map = build_successors(tasks, predecessors)
    rpw = {}
    for task in tasks:
        downstream = all_successors(task, succ_map)
        rpw[task] = times[task] + sum(times[s] for s in downstream)
    return rpw


def rpw_algorithm(tasks, times, predecessors, cycle_time):
    """
    Classic RPW line-balancing:
      1. Rank tasks by RPW descending.
      2. Open a new station; greedily assign eligible tasks in ranked order
         until none fit without violating TC or precedence.
      3. Repeat until all tasks are assigned.
    """
    rpw = compute_rpw(tasks, times, predecessors)
    ranked = sorted(tasks, key=lambda t: rpw[t], reverse=True)

    stations = []
    assigned_global = set()   # tasks committed to finished stations
    remaining = list(ranked)  # still-unassigned, sorted by RPW
    k = 1                     # station counter

    while remaining:
        st_tasks = []
        st_time = 0.0

        # Keep trying to add tasks until a full pass yields nothing
        improved = True
        while improved:
            improved = False
            for task in remaining:
                if task in st_tasks:
                    continue
                # predecessors must be in a PREVIOUS station OR earlier in THIS station
                eligible = assigned_global | set(st_tasks)
                preds_ok = all(p in eligible for p in predecessors.get(task, []))
                fits = st_time + times[task] <= cycle_time + 1e-9
                if preds_ok and fits:
                    st_tasks.append(task)
                    st_time += times[task]
                    improved = True

        if not st_tasks:
            # Safety-net: shouldn't happen with validated input
            break

        for t in st_tasks:
            remaining.remove(t)
            assigned_global.add(t)

        idle = max(0.0, cycle_time - st_time)
        stations.append({
            "station":    k,
            "tasks":      st_tasks,
            "total_time": round(st_time, 4),
            "idle_time":  round(idle, 4),
        })
        k += 1

    return stations, rpw, ranked


# ──────────────────────────────────────────────
#  ROUTES
# ──────────────────────────────────────────────

@app.route("/")
def index():
    return render_template("index.html")


@app.route("/balance", methods=["POST"])
def balance():
    data = request.get_json(force=True)
    tasks = [str(i) for i in range(1, 11)]

    try:
        # --- cycle time ---
        cycle_time = float(data.get("cycle_time", 0))
        if cycle_time <= 0:
            return jsonify({"error": "El TC debe ser mayor a 0."}), 400

        # --- task times ---
        times = {}
        for i in range(1, 11):
            t = float(data.get(f"time_{i}", 0))
            if t < 0:
                return jsonify({"error": f"El tiempo de la tarea {i} no puede ser negativo."}), 400
            times[str(i)] = t

        # --- predecessors ---
        predecessors = {}
        for i in range(1, 11):
            preds = [str(p) for p in data.get(f"pred_{i}", [])]
            predecessors[str(i)] = preds

        # --- validation: task time vs cycle time ---
        for i in tasks:
            if times[i] > cycle_time + 1e-9:
                return jsonify({
                    "error": (
                        f"El tiempo de la tarea {i} ({times[i]} h) "
                        f"supera el TC ({cycle_time} h). "
                        "Aumente el TC o reduzca el tiempo de esa tarea."
                    )
                }), 400

        # --- run RPW ---
        stations, rpw, ranked = rpw_algorithm(tasks, times, predecessors, cycle_time)

        total_work = sum(times[t] for t in tasks)
        n = len(stations)
        total_avail = n * cycle_time
        efficiency = round(total_work / total_avail * 100, 2) if total_avail else 0
        total_idle = round(total_avail - total_work, 4)

        return jsonify({
            "stations":        stations,
            "rpw":             {t: round(rpw[t], 4) for t in tasks},
            "ranked":          ranked,
            "times":           times,
            "cycle_time":      cycle_time,
            "n_stations":      n,
            "total_work_time": round(total_work, 4),
            "total_idle_time": total_idle,
            "efficiency":      efficiency,
        })

    except (ValueError, TypeError) as e:
        return jsonify({"error": f"Datos inválidos: {e}"}), 400
    except Exception as e:
        return jsonify({"error": f"Error interno: {e}"}), 500


if __name__ == "__main__":
    import threading, webbrowser
    threading.Timer(1.2, lambda: webbrowser.open("http://127.0.0.1:5000")).start()
    app.run(debug=True)