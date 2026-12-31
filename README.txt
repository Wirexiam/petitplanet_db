Petit Planet DB · Локальная исследовательская энциклопедия

Уже собранная версия
Откройте index.html в Chrome или Edge. Рядом нужны style.css, app.js, data.js и generated/images. Сеть и веб-сервер не требуются. Полный каталог SQL хранится в PetitPlanet.sqlite. Репозиторий содержит код и документацию, игровые материалы остаются на вашем компьютере.

Сборка из Git
Нужны CPython 3.10 с SQLite FTS5, установленный клиент Windows и доступ к PyPI при создании окружения. Команды PowerShell из корня репозитория

  py -3.10 -m venv .venv
  .\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
  Copy-Item config.example.json config.local.json
  .\.venv\Scripts\python.exe build.py

Копируйте шаблон только при первой настройке. Перед запуском измените client на каталог с config.ini и PetitPlanet_Data. В JSON используйте прямые слеши. Пути считаются относительно конфигурации. Шаблон рассчитан на соседнюю директорию PetitPlanet. Для одной сборки достаточно requirements.txt. Другой конфиг задаётся через --config.

Дополнительные входы
Без манифеста Sophon доступны файлы, Unity, открытые манифесты и медиа. Для блоков и проверки MD5 задайте snapshot_revision числом и ровно один из двух путей
  sophon_manifest — файл несжатого основного манифеста Sophon
  sophon_csv — каталог PPReader с files.csv и chunks.csv
Для другой ревизии обновите снимок либо отключите его. Параметр unity задаёт файлы относительно PetitPlanet_Data. Поддерживается проверенная раскладка v22 Windows. Изменения форматов требуют ревизии парсеров. Полное хеширование читает всю установку. Закройте программы, блокирующие замену SQLite, и предусмотрите место для копий.

Миграция
Скрипт копирует прежние базу и data.js в backups/<время>, создаёт временную базу по migrations/*.sql и повторно импортирует источники. Прежняя схема без user_version воспроизводится из клиента. Пользовательские таблицы и ручные изменения доступны только в копии. Начиная со схемы 2 переносятся releases и fingerprints других ревизий. Повторный запуск для той же ревизии заменяет её состояние. При необходимости восстановите оба файла из одной резервной папки и используйте совместимую версию интерфейса. Самая первая копия локальной установки хранится в backups/original вместе с исходным интерфейсом и скриптами.

Поиск и экспорт
На обзоре работает глобальный поиск, в других разделах поиск ограничен выборкой. Клавиша / ставит курсор в поиск. Для карточки используйте Enter. В «Системах» статус относится к тематической метке, в «Исследователе» к выбранной записи. Наименование идентификатора сохраняется. Пояснения и статусы отображаются на русском.
Кнопки JSON и CSV выгружают все совпадения. Для больших наборов используйте потоковый экспорт из SQLite

  .\.venv\Scripts\python.exe build.py --export scripts tags persona persona_mentions
  .\.venv\Scripts\python.exe build.py --export

Без списка создаются все разделы интерфейса в exports. Кодировка UTF-8. CSV с BOM и разделителем ; экранирует возможные формулы апострофом. Точные значения сохраняются в JSON и SQLite. Не распространяйте локальные выгрузки.

Проверки
  .\.venv\Scripts\ruff.exe check build.py ppdb tests
  .\.venv\Scripts\ruff.exe format --check build.py ppdb tests
  .\.venv\Scripts\python.exe -m unittest discover -s tests -v
  node --check app.js

Последние две локальные проверки рассчитаны на ревизию 1661945. Для первой нужна исходная база backups/original/PetitPlanet.sqlite, для второй установленный Chrome. В CI клиент не используется.

  .\.venv\Scripts\python.exe tests/verify_snapshot.py -v
  .\.venv\Scripts\python.exe tests/browser.py

Примеры SQL
  SELECT * FROM insect_fight;
  SELECT * FROM persona_mentions WHERE module='Qte';
  SELECT section, source, status FROM search WHERE search MATCH 'InsectFight';
  SELECT * FROM changes ORDER BY revision, kind, locator;
  SELECT * FROM scripts WHERE refs>0 ORDER BY refs DESC LIMIT 10;

Подробнее см. PROJECT_STATE.md, RESEARCH.md и DATA_SOURCES.md.
