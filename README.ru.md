# ESKD Altium Libraries

[English version](README.md) · [Веб-каталог компонентов](https://nomatin.github.io/ESKD-altium-libraries/)

Библиотека для Altium Designer 24 с УГО по ЕСКД и IEC, общими посадочными местами, 3D- и SPICE-моделями.

| Библиотека | Файл Altium | База компонентов |
| --- | --- | --- |
| ЕСКД (русский) | `MY_LIB.DbLib` | `MY_LIB.xlsx` |
| IEC (английский) | `MY_LIB_IEC.DbLib` | `MY_LIB_IEC.xlsx` |

ID компонентов совпадают в обеих базах. Состав, параметры, УГО, футпринты и 3D-модели доступны в [веб-каталоге](https://nomatin.github.io/ESKD-altium-libraries/).

## Подключение

1. Установите Altium Designer 24 (64 бит), Microsoft Excel и 64-разрядный Microsoft ACE OLE DB. Для ЕСКД нужен шрифт Altium GOST Type A.
2. Клонируйте репозиторий и создайте отдельную рабочую копию для Altium.
3. Настройте пути к базам и подключите одну или обе DbLib в **Preferences → Data Management → File-based Libraries**.

Пошаговая [инструкция по установке и обновлению](docs/INSTALLATION.md).

## Документация

- [Правила оформления компонентов и футпринтов](docs/LIBRARY_RULES.md)
- [Технологические ограничения посадочных мест](docs/DFM_EXCEPTIONS.md)
- [Добавление и проверка компонентов](docs/MAINTAINING.md)
- [SPICE-модели](Simulation/README.md)
- [Сборка веб-каталога](web-catalog/README.md)

Перед применением сверяйте параметры, распиновку и посадочное место с даташитом конкретного изделия.

## Лицензия

Авторские материалы: [CC BY-NC 4.0](LICENSE). Сторонние CAD-модели, даташиты и другие материалы сохраняют собственные условия использования: [уведомления](THIRD_PARTY_NOTICES.md).
