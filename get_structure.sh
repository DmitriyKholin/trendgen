#!/bin/bash

if ! command -v tree &> /dev/null; then
    echo "Устанавливаю утилиту tree..."
    apt-get install -y tree
fi

# 🛑 1. Мусор Фронтенда
FRONTEND_JUNK="node_modules|.next|dist|build|out|.turbo|turbopack|static|*.map|coverage|.swc|*._.js|node_modules_*.js|_next-internal_*.js|*root-of-the-server*.js"

# 🛑 2. Мусор Бэкенда
BACKEND_JUNK="__pycache__|venv|.venv|env|*.pyc|*.pyo|.pytest_cache|.mypy_cache|.ruff_cache"

# 🛑 3. Общий мусор (Git, IDE, логи, мак-файлы)
COMMON_JUNK=".git|.vscode|.idea|*.log|.DS_Store|*.cache"

# 🛑 4. Специфичные папки и файлы проекта (которые нам не нужны)
CUSTOM_JUNK="browser"

# Объединяем всё в одно правило
IGNORE="$FRONTEND_JUNK|$BACKEND_JUNK|$COMMON_JUNK|$CUSTOM_JUNK"

echo "========================================"
echo "📁 Финальная чистая структура проекта"
echo "========================================"

# Выводим в консоль красиво
tree -aC -I "$IGNORE" --dirsfirst

# Сохраняем в текстовый файл
tree -a -I "$IGNORE" --dirsfirst > structure.txt

echo "========================================"
echo "✅ Готово! Папка 'browser' исключена из структуры."
