# Подключение к Altium Designer

## Требования

- Windows, Altium Designer 24 (64 бит);
- Microsoft Excel, 64-разрядный [Microsoft ACE OLE DB](https://support.microsoft.com/en-us/access/download-and-install-microsoft-365-access-runtime);
- Altium GOST Type A для ЕСКД;
- Git и Python 3.10+ для переноса каталога.

## Установка

```sh
git clone --branch dev https://github.com/nomatin/ESKD-altium-libraries.git
```

Документация описывает ветку dev. Для основной ветки используйте `--branch main` и её инструкцию. Храните чистый Git-каталог отдельно от рабочей установки.

Скопируйте полное дерево без `.git` в рабочую папку (например, `D:\Altium\MY_LIB`). Из её корня подготовьте пути:

```powershell
python -m pip install -r utils/requirements-qa.txt
python utils/prepare_local_catalog.py --windows-root "D:\Altium\MY_LIB" --output prepared-catalog
```

Утилита создаёт две DbLib и две XLSX в новой папке, меняет только пути к базам и локальным документам. Проверьте отчёт, сделайте резервную копию четырёх оригиналов и замените их подготовленными файлами **в корне рабочей библиотеки**. Не подключайте базу из `prepared-catalog`.

1. Откройте DbLib в Altium (**File → Open**).
2. В **Source of Connection → Use Connection String** убедитесь, что Data Source указывает на соответствующую XLSX. Провайдер: `Microsoft.ACE.OLEDB.12.0`, Extended Properties: `Excel 12.0 Xml;HDR=YES;IMEX=1`.
3. Нажмите **Connect**, убедитесь в доступности таблиц и сохраните.
4. **Preferences → Data Management → File-based Libraries → Installed → Install → Install from file**: выберите нужную DbLib.
5. В **Components** выберите русскую таблицу ЕСКД или английскую IEC и найдите компонент по ID/MPN. Подключать SchLib и PcbLib отдельно не требуется.

Для IEC используется отдельная DbLib и XLSX с теми же футпринтами. УГО IEC отображается в режиме Normal. После ручного редактирования XLSX в Excel выполните полный пересчёт Ctrl+Alt+F9, сохраните и закройте книгу: ACE читает кэш формул.

## Столбцы панели Components

Закройте Altium после первого открытия подключённых баз. Запустите из корня:

```powershell
.\utils\configure_component_browser.cmd -CheckOnly
.\utils\configure_component_browser.cmd
```

Утилита PowerShell не требует прав администратора, применяет профили из `Settings/component_browser.json` для ЕСКД и IEC. Резервные копии создаются в `Backup/ComponentBrowser/`; для отката запустите `utils/restore_component_browser.cmd`. [Состав столбцов](COMPONENT_BROWSER.md). Подробности и выбор профиля: [утилиты](../utils/README.md).

## Обновление

В чистой Git-копии, закрыв Excel и файлы библиотеки в Altium, выполните `git pull --ff-only`. Создайте новую рабочую копию, повторно подготовьте пути и проверьте обе DbLib (размещение УГО, footprint, STEP, даташит и SPICE-привязка). Предыдущую установку сохраните для отката.

Для ранее размещённых компонентов используйте **Tools → Update Parameters From Database**, предварительно проверив изменения и ECO на копии проекта. Обновление файлов библиотеки не обновляет автоматически компоненты на существующих платах.
