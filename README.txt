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

Текст и диалоги
Проверка TextAsset, поля Sprite и структурные индексы включены при обычной сборке. Для известной таблицы реплик добавьте в dialogue_sources пару "имя_файла#pathID" и "JSON", "CSV" или "TSV". Обязательны поля id, speaker, text. Необязательны locale и next. JSON принимает массив или объект с полем dialogues. Указатель next хранится как исходное значение, в том числе при отсутствии адресата. Не добавляйте служебные словари.

Английская озвучка, необязательно
1. Соберите базу как обычно с пустыми voice_results и voice_review и выключенным listening_samples. Для работы со звуком установите отдельные зависимости
  .\.venv\Scripts\python.exe -m pip install -r requirements-voice.txt
2. В voice_models укажите два локальных каталога моделей CTranslate2 Whisper tiny и small под ключами tiny и small. В каждом нужны model.bin, tokenizer.json и config.json. Модели не входят в проект. Распознавание работает локально без запроса сведений об игре.
3. Проверьте несколько записей и продолжите на том же устройстве
  .\.venv\Scripts\python.exe -m ppdb.transcribe --device cpu --limit 8
  .\.venv\Scripts\python.exe -m ppdb.transcribe --device cpu
Для подходящего окружения CUDA использовались --device cuda --workers 4 --batch 32. Кэш пополняется после каждого пакета. Для смены вычислительного режима, параметров или токенизатора сохраните старый кэш отдельно и начните с пустого. Число пар после --limit отражает только обработанную часть.
4. Задайте voice_results путём generated/control/voice-<ревизия>.sqlite, подставив номер ревизии. Повторите build.py. Смотрите «Исследователь» → «Английские записи · ASR» и «Покрытие игрового контента».
5. Для разметки укажите voice_review путём к локальному JSON в generated/control. Объект содержит номер revision и массив evidence. Поля каждой записи — id строкой, sha256 из voice_readings, kind, subject, label, description. Допустимы self (говорящий представился в обеих версиях), story (сюжетный фрагмент), mention (упоминание), name (название с описанием), item (предмет с известными характеристиками). Для item также нужны attribute, целое value и unit. Фиксируйте только значения из источника. Для проигрывателя включите listening_samples и повторите сборку. WAV создаются только для выбранных записей в generated/speech. Прежние файлы остаются локально.
6. Сводка и экспорт
  SELECT * FROM coverage ORDER BY stage;
  SELECT count(*) FROM voice_readings WHERE agreement=1;
  .\.venv\Scripts\python.exe build.py --export coverage speech_lines content_evidence

У ASR статус verify. Совпадение слов не гарантирует правильное написание имени или полноту фразы. Расшифровки, аудио и рабочая разметка исключены из Git.

Оригинальная локализация и производные источники, схема 5
Результаты и ограничения приведены в LOCALIZATION.md. При обычной сборке аудит выполняется автоматически. Для расширенной проверки на локальном снимке и экспорта выполните
  .\.venv\Scripts\python.exe -m ppdb.check_localization
  .\.venv\Scripts\python.exe build.py --export text_layers official_strings localized_lines localization_sources transcriptions machine_translations subtitle_ocr package_languages localization_scripts localization_audit

На ревизии 1661945 оставьте localization_tables пустым. Для другой ревизии добавляйте туда только проверенные игровые источники. Пример схемы двух вымышленных таблиц
  [
    {"collection":"demo","role":"strings","locale":"ru","source":"PetitPlanet_Data/StreamingAssets/demo.json","format":"JSON","keys":["strings"]},
    {"collection":"demo","role":"links","locale":"ru","source":"PetitPlanet_Data/Persistent/demo.tsv","format":"TSV","columns":{"id":"TextID","speaker":"Actor","quest":"QuestID","line":"LineID"}}
  ]
Путь source берётся из files либо задаётся как имя_файла_Unity#pathID для TextAsset. Указывайте только доступные файлы в пределах установки. Поддерживаются JSON (список записей или словарь ID → текст), CSV, TSV, DataPack v5 и protobuf. Для UTF без BOM задайте encoding из utf-8, utf-16-le, utf-16-be, utf-32-le, utf-32-be. Поле keys задаёт путь внутри JSON. При наличии columns перечислите все нужные соответствия. В strings обязательны id и text. В links нужен id текста и хотя бы одно из speaker, quest, line. Язык берётся из locale строки или описания. Повтор ID в одной коллекции и языке останавливает сборку. Для protobuf укажите repeated (номер поля с повторяющимися сообщениями) и fields, например {"id":1,"text":2}. Это пример синтетической схемы. Поддержаны беззнаковые varint, fixed32, fixed64 и UTF-8. Для старого dialogue_sources можно задать язык в dialogue_locales по тому же ключу. Без языка используется und.

Входы mt_input и ocr_input принимают пути к локальным файлам JSONL в UTF-8. Одна строка содержит объект с полями revision, engine, locale и text. Для перевода добавьте строковый id аудио, clip_sha, model, model_sha и input_sha (SHA-256 точной транскрипции в UTF-8). Для OCR добавьте frame (имя изображения относительно папки JSONL), image_sha, time_ms и при наличии confidence в диапазоне от 0 до 1. Внешние сервисы не вызываются. Модули переводчика и распознавания изображения не входят в импортёр. Храните входы и кадры в generated. Сборка читает их заново. Без входов соответствующие разделы остаются пустыми.

Обозреватель Unity
После первой сборки базы в корне проекта выполните
  .\.venv\Scripts\python.exe -m ppdb.integrity
  .\.venv\Scripts\python.exe -m ppdb.explorer
  .\.venv\Scripts\python.exe tests/verify_explorer.py -v
  .\.venv\Scripts\python.exe tests/browser_explorer.py

Откройте explorer.html, ссылку на главной странице или UnityExplorer.cmd. Запуск без параметров открывает последнюю сборку. При отсутствии каталога запускной файл собирает его из SQLite схемы 5. После обновления клиента повторите сборку базы, проверку сумм и построение каталога. Проверка файлов в браузере показывает последний отчёт с датой. Проход ppdb.integrity независим от сборки каталога, возвращает ненулевой код при расхождениях и не исправляет файлы.

Автономный режим
Перетащите доверенный открытый файл или папку в UnityExplorer.cmd. Этот режим не использует клиентскую конфигурацию и SQLite. Команда для терминала
  .\.venv\Scripts\python.exe -m ppdb.explorer --input "путь к файлу или папке"
Откройте generated/custom/index.html. Новый импорт заменяет каталог custom, сохраняя основной в generated/explorer. При выборе папки сканируются подпапки. Обрабатываются сигнатура UnityFS и заголовки SerializedFile версий 17–22. Соседний поток .resS читается только внутри каталога входа. Успешное распознавание заголовка не гарантирует поддержку полей. Избегайте непроверенных файлов. На очень больших папках каталог может потребовать значительной памяти.

В дереве выберите файл, затем тип или «Все объекты». Клавиша / переводит в поиск. Поиск подстроки охватывает имя, класс, pathID, источник, SHA-256 и предпросмотр текста. Навигация по связям работает в обе стороны. Escape возвращает к предыдущей карточке. Модель вращается перетаскиванием или стрелками. Кнопки сохраняют PNG, OBJ, исходную полезную нагрузку TextAsset, JSON одной карточки либо CSV всей выборки. В CSV значения с риском формулы получают апостроф. Точные ID в JSON представлены строками. Каталог и файлы ресурсов предназначены только для локального использования. Старые файлы в resources автоматически не удаляются.
