#!/bin/bash

# 1. ТЕ ЖЕ САМЫЕ правила исключений, что и для структуры
FRONTEND_JUNK="node_modules|.next|dist|build|out|.turbo|turbopack|static|*.map|coverage|.swc|*._.js|node_modules_*.js|_next-internal_*.js|*root-of-the-server*.js"
BACKEND_JUNK="__pycache__|venv|.venv|env|*.pyc|*.pyo|.pytest_cache|.mypy_cache|.ruff_cache"
COMMON_JUNK=".git|.vscode|.idea|*.log|.DS_Store|*.cache"
CUSTOM_JUNK="browser"

IGNORE="$FRONTEND_JUNK|$BACKEND_JUNK|$COMMON_JUNK|$CUSTOM_JUNK"

# Файл, куда всё сохранится
OUTPUT_FILE="codebase.txt"
> "$OUTPUT_FILE" # Очищаем файл перед началом

echo "========================================"
echo "⏳ Собираем код проекта в $OUTPUT_FILE..."
echo "========================================"

# Используем tree, чтобы получить плоский список файлов, применяя наши фильтры
tree -a -I "$IGNORE" -f -i --noreport | while read -r FILE; do
    # Проверяем, что это файл, а не папка
    if [ -f "$FILE" ]; then
        
        # Исключаем lock-файлы (они текстовые, но огромные и бесполезные)
        if [[ "$FILE" == *"package-lock.json"* || "$FILE" == *"yarn.lock"* || "$FILE" == *"pnpm-lock.yaml"* || "$FILE" == *"poetry.lock"* ]]; then
            continue
        fi

        # Исключаем файлы картинок и векторов по расширениям, если они проскочили
        if [[ "$FILE" == *.svg || "$FILE" == *.png || "$FILE" == *.jpg || "$FILE" == *.jpeg || "$FILE" == *.ico || "$FILE" == *.webp ]]; then
            continue
        fi

        # Проверяем, что файл текстовый (а не бинарный, вроде скомпилированных данных)
        if file --mime "$FILE" | grep -q 'charset=binary'; then
            continue
        fi

        echo "Добавляю: $FILE"
        
        # Записываем в файл в формате, удобном для нейросетей (с разметкой)
        echo "================================================================" >> "$OUTPUT_FILE"
        echo "Файл: $FILE" >> "$OUTPUT_FILE"
        echo "================================================================" >> "$OUTPUT_FILE"
        cat "$FILE" >> "$OUTPUT_FILE"
        echo -e "\n\n" >> "$OUTPUT_FILE"
    fi
done

echo "========================================"
echo "✅ Готово! Весь чистый код сохранен в файле: $OUTPUT_FILE"
echo "Теперь этот файл можно смело загружать в ChatGPT/Claude!"
