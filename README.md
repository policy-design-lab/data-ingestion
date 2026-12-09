# Command-Line-Interface to Manage Policy Design Lab Database (PostgreSQL)

## Installation

```bash
python3 -m venv venv
source venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt
```

## Usage

```bash
usage: main.py [-h] --db_name DB_NAME [--db_user DB_USER] [--db_password DB_PASSWORD] [--db_host DB_HOST] [--db_port DB_PORT] [--drop_existing] [--log_level LOG_LEVEL] [--create-tables] [--create-database] [--create-schema]
               [--schema-name SCHEMA_NAME] [--init-tables] [--insert-data]

Create a PostgreSQL database and tables, and insert/update data into the tables.

options:
  -h, --help            show this help message and exit
  --db_name DB_NAME, -d DB_NAME
                        Name of the database to create
  --db_user DB_USER, -u DB_USER
                        Username to connect to the database
  --db_password DB_PASSWORD, -p DB_PASSWORD
                        Password to connect to the database. We STRONGLY RECOMMEND using .pgpass file. If you use .pgpass file, this command-line argument can be ignored.
  --db_host DB_HOST     Host of the database
  --db_port DB_PORT     Port of the database
  --drop_existing, -x   Drop existing database if exists
  --log_level LOG_LEVEL, -l LOG_LEVEL
                        Log level
  --create-tables, -c   Create tables
  --create-database, -C
                        Construct database if it does not exist.
  --create-schema, -S   Create schema if it does not exist.
  --schema-name SCHEMA_NAME, -N SCHEMA_NAME
                        Name of the new schema, default pdl.
  --init-tables, -i     Initialize tables
  --insert-data, -I     Insert data
```

## Example

```bash
python main.py -d "pdl_db" -u '' -p '' -c -C -i
```

## Populate congressional district names

After creating the schema from branch 116, populate district reference rows
from the bundled district shapefile (no downloads):

```bash
cd src
../venv/bin/python populate_congressional_districts.py --db_name YOUR_DATABASE --db_user YOUR_USER
```

Use `.pgpass` or `PGPASSWORD` for authentication. Optional arguments:
`--schema-name pdl`, `--congress 119`, `--db_host localhost`, `--db_port 5432`,
and `--district-data-dir PATH` (root containing `<congress>/districts/`).
Rerunning updates names without changing existing district IDs.
