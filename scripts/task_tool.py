"""Small command line interface to the task definitions, used by the Bash scripts.

Usage:
  python scripts/task_tool.py render <task_id> <tdd|test_after>   rendered prompt (aborts on leftover placeholders)
  python scripts/task_tool.py get <task_id> <field>               one field of tasks/<task_id>/task.json
  python scripts/task_tool.py schedule <runs_per_condition> <seed> <task_id> [<task_id> ...]
      CSV schedule: per block every task x condition once, in random order (seeded)
"""
import random
import sys

import common


def main(argv):
    sys.stdout.reconfigure(encoding="utf-8", newline="\n")
    try:
        if argv[0] == "render" and len(argv) == 3:
            sys.stdout.write(common.render_prompt(argv[1], argv[2]))
        elif argv[0] == "get" and len(argv) == 3:
            value = common.load_task(argv[1])[argv[2]]
            print(value if isinstance(value, str) else " ".join(value))
        elif argv[0] == "schedule" and len(argv) >= 4:
            runs, seed, tasks = int(argv[1]), int(argv[2]), argv[3:]
            for task_id in tasks:
                common.load_task(task_id)
            rng = random.Random(seed)
            print("slot,block,task_id,condition,run_id")
            slot = 0
            for block in range(1, runs + 1):
                entries = [(t, c) for t in tasks for c in common.CONDITIONS]
                rng.shuffle(entries)
                for task_id, condition in entries:
                    slot += 1
                    print(f"{slot},{block},{task_id},{condition},{block}")
        else:
            sys.exit(__doc__)
    except (ValueError, KeyError, OSError) as error:
        sys.exit(f"error: {error}")


if __name__ == "__main__":
    main(sys.argv[1:])
