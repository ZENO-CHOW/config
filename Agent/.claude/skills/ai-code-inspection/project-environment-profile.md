# 项目环境档案

本文件记录 `ai-code-inspection` 使用的稳定环境事实。

不得在这里记录临时运行状态、Step 输出、命令日志、检查发现或执行历史。只有稳定项目环境事实变化时，才允许更新本文件。

本文件是模板。首次在具体项目中使用 `ai-code-inspection` 前，必须先检查当前仓库的真实文件、包管理器、脚本、框架、CI/CD 和数据库迁移方式，再填写或更新本档案。不得从其他项目复制环境事实。

## 工作区

workspace:
  package_manager: pip / requirements.txt
  monorepo: false
  workspace_packages:
    - drawing_process_agent
  root_scripts:
    build: python -m compileall -q drawing_process_agent tests main.py
    test: python -m unittest discover -s tests -p "test_*.py" -v
    verify: python -m mypy drawing_process_agent tests main.py

## 前端

frontend:
  present: false
  path:
  framework:
  language:
  build_tool:
  router:
  state_management:
  ui_library:
  test_runner:
  package_scripts:
    build:
    test:
    test_coverage:

## 后端

backend:
  present: true
  path: drawing_process_agent
  framework: Python package and CLI
  language: Python 3.10
  orm: none
  database: none
  validation: Pydantic 2 strict models and mypy strict mode
  test_runner: unittest
  package_scripts:
    build: python -m compileall -q drawing_process_agent tests main.py
    build_deploy:
    test: python -m unittest discover -s tests -p "test_*.py" -v
    test_integration:
    test_coverage:
    orm_generate:
    schema_validate:
    migrate_dev:

## 远程平台与 CI/CD

ci_cd:
  remote_platform: git
  ci_enabled: false
  workflow_path: none
  ci_capabilities: []

## 日常验证命令

validation_commands:
  broad_verify: python -m compileall -q drawing_process_agent tests main.py; python -m mypy drawing_process_agent tests main.py; python -m unittest discover -s tests -p "test_*.py" -v
  root_build: python -m compileall -q drawing_process_agent tests main.py
  root_test: python -m unittest discover -s tests -p "test_*.py" -v
  frontend_test:
  backend_test: python -m unittest discover -s tests -p "test_*.py" -v
  schema_validate:

## 数据库迁移处理

database_migrations:
  schema_path: none
  migration_path: none
  routine_schema_validation: not applicable
  migration_deploy_command: not applicable
  migration_execution_policy: 常规代码检查 Skill 不执行数据库迁移命令；只有开发者明确确认目标数据库、目标环境和具体命令后，才能进入相应操作。
