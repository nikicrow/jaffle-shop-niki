# Claude Context for Jaffle Shop Project

## About the User

- **Role:** Data Scientist / Machine Learning Engineer
- **Focus:** dbt for ML purposes
- **Purpose:** Using this repo to experiment with dbt concepts and features

---

## Project Workflow

### Planning Structure

```
claude_plans/
├── CLAUDE_CONTEXT.md    # This file - context for Claude
├── active/              # Current work in progress
│   └── [task_name].md   # Active plan being worked on
└── complete/            # Finished work
    └── [task_name].md   # Completed plans (moved from active/)
```

### Workflow

1. Create a plan file in `claude_plans/active/` for new tasks
2. Work through the plan, updating as needed
3. Move to `claude_plans/complete/` when done

---

## Project Configuration

### Database Targets

| Target     | Command                       | Use Case                    |
|------------|-------------------------------|-----------------------------|
| PostgreSQL | `dbt build` (default)         | Local development (free)    |
| Redshift   | `dbt build --target redshift` | Cloud/production testing    |

### Key Files

| File | Purpose |
|------|---------|
| `~/.dbt/profiles.yml` | Database connection profiles (postgres + redshift) |
| `CLAUDE.md` | Project-specific dbt instructions |
| `claude_plans/` | Planning and tracking for Claude-assisted work |

---

## Completed Work

### db_migration (2025-01-25)
Migrated from Redshift Serverless to local PostgreSQL 15 as default target, while keeping Redshift available via `--target redshift`.

---

## Notes for Future Sessions

- The `dist` and `sort` keys in mart models are Redshift-specific but harmlessly ignored by PostgreSQL
- The `cents_to_dollars` macro has adapter-specific implementations (postgres, redshift, bigquery, fabric)
- `data_quality_audit/` folder contains a separate Python-based audit system that connects to Redshift directly (not via dbt)
