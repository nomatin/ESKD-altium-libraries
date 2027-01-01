# Веб-каталог

[Открыть каталог](https://nomatin.github.io/ESKD-altium-libraries/)

Статический сайт на GitHub Pages. Параметры, УГО, футпринты и 3D извлекаются из исходных XLSX, SchLib и PcbLib. Просмотрщик поддерживает поиск, серии, переключение слоёв футпринта и вращение STEP (WebGL 2).

## Локальная сборка

Linux, Python 3.12, KiCad 10 с Python pcbnew, Node/npm, Cairo, Fontconfig, OSIFont и Chromium. Из корня репозитория:

```sh
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r web-catalog/requirements-lock.txt
python -m playwright install --with-deps chromium
npm ci --ignore-scripts --prefix web-catalog/tools/viewer-deps
python utils/validate_pin_geometry.py .
python web-catalog/tools/build_site.py --repo . --out web-catalog/dist
python web-catalog/tools/validate_site.py --repo . --out web-catalog/dist --report web-catalog/validation.json
python web-catalog/tools/prepare_pages.py --source web-catalog/dist --out web-catalog/emulation
python web-catalog/tools/preview.py --root web-catalog/emulation
```

При необходимости задайте `KICAD_PYTHON=/usr/bin/python3` и `CHROMIUM_BIN=/path/to/chromium`. Для готового локального архива используйте `START_PREVIEW.cmd` (Windows) или `python3 preview.py`. Открывать index.html через file:// не нужно.

## Публикация

[Workflow](../.github/workflows/catalog-pages.yml) собирает и тестирует каталог при push в dev, затем публикует артефакт. В Settings → Pages источник GitHub Actions; среда github-pages разрешает dev. KiCad используется только при сборке.

STEP с совпадающим SHA загружаются напрямую из GitHub по коммиту, embedded STEP извлекаются в `catalog-assets/`. Генерируемые данные не коммитятся.

## Точность

Отображение УГО использует декодирование SchLib и приближённые шрифты. Футпринт показывает исходную библиотечную геометрию, а не технологические правила конкретной платы. Плата в 3D — условный купон. Дефектные STEP и неизвестные модели помечаются, а не заменяются выдуманными деталями. Для критичной механики проверяйте CAD и даташит.

[3D-просмотрщик](tools/STEP_VIEWER.md) · [Правила дизайна](DESIGN.md) · [Сведения о сторонних материалах](../THIRD_PARTY_NOTICES.md).
