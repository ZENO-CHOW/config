# 项目环境档案
workspace:
  package_manager: pip / requirements.txt / requirements-dev.txt
  monorepo: false
  workspace_packages: [design_instruction_review, processing_designreview, review_app]
  root_scripts:
    build: python -m compileall -q src tests local_review.py
    test: python -m pytest
    verify: python -m mypy
frontend:
  present: false
backend:
  present: true
  path: src
  framework: Python packages and CLI
  language: Python >=3.11,<3.13
  orm: none
  database: SQLite for source_first artifacts; MySQL for standard versions
  validation: Pydantic 2 and mypy strict
  test_runner: pytest / unittest
ci_cd:
  remote_platform: git
  ci_enabled: false
  workflow_path: none
validation_commands:
  root_build: python -m compileall -q src tests local_review.py
  root_test: python -m pytest
  backend_test: python -m pytest
  broad_verify: python -m mypy
  schema_validate: not applicable
database_migrations:
  schema_path: src/design_instruction_review/drivers/persistence/sqlite_store.py
  migration_path: none
  routine_schema_validation: not applicable
  migration_execution_policy: Routine inspection does not execute database migrations.
