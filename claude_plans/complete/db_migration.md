# Migrate dbt from Redshift Serverless to Local PostgreSQL

## Goal

Configure the Jaffle Shop dbt project to run on a local PostgreSQL 15 database while maintaining the ability to easily switch back to Redshift Serverless.

---

## Current State

- Existing `profiles.yml` at `C:\Users\nikil\.dbt\profiles.yml` with Redshift config
- Two models have Redshift-specific configs (`dist`, `sort` keys) - these will be ignored by PostgreSQL
- `cents_to_dollars` macro already has PostgreSQL implementation (no changes needed)

---

## Changes Required

### 1. Update `profiles.yml`

**Location:** `C:\Users\nikil\.dbt\profiles.yml`

**Before:**
```yaml
jaffle_shop:
  target: dev
  outputs:
    dev:
      type: redshift
      host: dbt-dev-workgroup...
      ...
```

**After:**
```yaml
jaffle_shop:
  target: postgres  # Default to local PostgreSQL
  outputs:
    # Local PostgreSQL (default)
    postgres:
      type: postgres
      host: localhost
      port: 5432
      user: postgres
      password: <your_postgres_password>
      dbname: jaffle_shop
      schema: public
      threads: 4

    # Redshift Serverless (switch with --target redshift)
    redshift:
      type: redshift
      host: dbt-dev-workgroup.891584936608.ap-southeast-2.redshift-serverless.amazonaws.com
      port: 5439
      user: niki_admin_redshift
      password: <your_redshift_password>
      dbname: dev
      schema: waffles
      threads: 4
      keepalives_idle: 240
      connect_timeout: 100
```

**Switching between targets:**

| Target     | Command                      |
|------------|------------------------------|
| PostgreSQL | `dbt build` (default)        |
| Redshift   | `dbt build --target redshift`|

---

### 2. Create PostgreSQL Database

#### Option A: Using pgAdmin (GUI)

1. **Open pgAdmin 4** (should be installed with PostgreSQL 15)
2. **Connect to your local server** (usually called "PostgreSQL 15" in the left sidebar)
3. **Right-click on "Databases"** → **Create** → **Database...**
4. **Enter database name:** `jaffle_shop`
5. **Click Save**
6. **Create the raw schema:**
   - Expand "jaffle_shop" → Right-click on "Schemas" → **Create** → **Schema...**
   - **Enter schema name:** `raw`
   - **Click Save**

#### Option B: Using psql (Command Line)

1. **Open Command Prompt** (or PowerShell)

2. **Connect to PostgreSQL:**
   ```bash
   psql -U postgres -h localhost
   ```
   *(Enter your password when prompted)*

3. **Create the database:**
   ```sql
   CREATE DATABASE jaffle_shop;
   ```

4. **Connect to the new database:**
   ```sql
   \c jaffle_shop
   ```

5. **Create the raw schema:**
   ```sql
   CREATE SCHEMA raw;
   ```

6. **Exit:**
   ```sql
   \q
   ```

---

### 3. Install dbt-postgres Adapter

```bash
pip install dbt-postgres
```

---

### 4. No Model Changes Needed

The `dist` and `sort` keys in `customers.sql` and `orders.sql` are Redshift-specific. PostgreSQL's dbt adapter will simply ignore these configs - **no code changes required**.

The `cents_to_dollars` macro in `cents_to_dollars.sql` already has a `postgres__cents_to_dollars` implementation that will be used automatically.

---

## Files Modified

| File | Action | Notes |
|------|--------|-------|
| `C:\Users\nikil\.dbt\profiles.yml` | Modify | Add postgres target, rename redshift target, change default |

---

## Verification Steps

After implementation, run these commands:

### 1. Test PostgreSQL connection
```bash
dbt debug
```

### 2. Load seed data
```bash
dbt seed --full-refresh --vars '{"load_source_data": true}'
```

### 3. Build all models
```bash
dbt build
```

### 4. Verify Redshift still works (optional)
```bash
dbt debug --target redshift
```

---

## Summary

- **Only one file changes:** `profiles.yml`
- **No model or macro changes needed**
- **Switch targets anytime** with `--target postgres` or `--target redshift`
- **Default will be PostgreSQL** to avoid AWS charges
