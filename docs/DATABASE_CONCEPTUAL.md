# Концептуальна модель LinkUp

Модель для Львова описує обліковий запис, анкету й уподобання, активності та склад, соціальні зв’язки, комунікації й модерацію. Цільові сценарії охоплюють P0–P2. 18+, п’ять фото, особисті чати між друзями, приватні активності, запрошення й підтвердження email є робочими припущеннями. PostgreSQL — кандидат на рівні фізичної моделі. [Відкриті питання](OPEN_QUESTIONS.md)

## Сутності

| Сутність | Призначення |
| --- | --- |
| users | Обліковий запис і приватна автентифікація |
| user_profiles | Профіль та налаштування видимості |
| user_photos | Аватар і додаткові фото |
| districts | Довідник районів Львова |
| categories | Категорії активностей |
| interests | Довідник інтересів |
| user_interests | Вибрані інтереси профілю |
| goals | Довідник цілей використання |
| user_goals | Вибрані цілі профілю |
| user_preferences | Одиничний набір уподобань |
| user_preferred_categories | Бажані категорії |
| activities | Активність, організатор та її стан |
| join_requests | Заявка і стан участі, єдине джерело членства |
| friendships | Запит або дружба для канонічної пари |
| favorites | Обрані активності |
| blocked_users | Напрямлений персональний блок |
| activity_invitations | Адресні запрошення за Q05 |
| conversations | Груповий або особистий діалог |
| messages | Впорядковані повідомлення чату |
| conversation_read_states | Особистий курсор прочитання |
| reviews | Оцінка і текст відгуку |
| reports | Скарга і стан розгляду |
| moderation_actions | Історія службових дій |
| notification_events | Незмінна подія для кількох одержувачів |
| notifications | Доставка події конкретному користувачу |
| search_history | Параметри окремого пошуку та його власник |
| search_categories | Вибрані категорії пошуку |
| search_interests | Вибрані інтереси пошуку людей |
| search_goals | Вибрані цілі пошуку людей |
| sessions | Окремі відкличні сесії |
| account_tokens | Одноразові посилання відновлення і підтвердження |

## Зв’язки та обов’язковість

Кратність у другому стовпці — кількість батьків на один дочірній екземпляр. У третьому — кількість дочірніх на одного батька. Новий активний акаунт має рівно один профіль, завершена анкета має один набір уподобань, а нова активність отримує один груповий чат в тій самій транзакції. Кратність 0..1 у схемі враховує закриття, імпорт і технічний проміжний стан.

| Батько → дочірня сутність і роль | Батьків | Дочірніх | Бізнес-підстава |
| --- | --- | --- | --- |
| users → user_profiles (user_id) | 1 | 0..1 | Профіль успадковує ідентичність власника та вилучається окремо від історії акаунта. |
| user_profiles → user_photos (user_id) | 1 | 0..* | Фото належать профілю й дотримуються його видимості. Галерея може бути порожньою. |
| user_profiles → user_interests (user_id) | 1 | 0..* | Профіль зберігає довільну множину виборів, зокрема порожню. |
| interests → user_interests (interest_id) | 1 | 0..* | Один довідниковий інтерес може об’єднати багато профілів без копіювання назви. |
| user_profiles → user_goals (user_id) | 1 | 0..* | Користувач може мати кілька цілей пошуку. |
| goals → user_goals (goal_id) | 1 | 0..* | Одна канонічна ціль використовується у фільтрах для різних профілів. |
| user_profiles → user_preferences (user_id) | 1 | 0..1 | Один набір уподобань на профіль дає єдині значення діапазонів. |
| districts → user_preferences (district_id) | 0..1 | 0..* | Район є необов’язковою видимою уподобаною територією, не домашньою адресою. |
| user_preferences → user_preferred_categories (user_id) | 1 | 0..* | Кожен набір уподобань може містити кілька категорій. |
| categories → user_preferred_categories (category_id) | 1 | 0..* | Категорія використовується різними профілями та може зберігатися в їхній історії після архівації. |
| users → activities (host_id) | 1 | 0..* | Організатор керує подією і займає одне місце. |
| categories → activities (category_id) | 1 | 0..* | Єдина категорія робить фільтри та статистику однозначними. |
| districts → activities (district_id) | 0..1 | 0..* | Ярлик району за потреби підсилює добірку за уподобанням. |
| activities → join_requests (activity_id) | 1 | 0..* | Усі заявки на ту саму активність підпорядковуються єдиній місткості. |
| users → join_requests (user_id) | 1 | 0..* | Один заявник може брати участь у багатьох різних активностях за заявками. |
| users → friendships (user_low_id) | 1 | 0..* | Менший ID задає перший кінець канонічної пари. |
| users → friendships (user_high_id) | 1 | 0..* | Більший ID задає другий кінець і виключає дзеркальну копію. |
| users → favorites (user_id) | 1 | 0..* | Збереження й вилучення з обраного належить власнику. |
| activities → favorites (activity_id) | 1 | 0..* | Одна активність може бути збережена багатьма користувачами. |
| users → blocked_users (blocker_id) | 1 | 0..* | Ініціатор має право зняти лише власний напрямок. |
| users → blocked_users (blocked_id) | 1 | 0..* | Одержувач отримує обмеження контакту незалежно від згоди. |
| activities → activity_invitations (activity_id) | 1 | 0..* | Запрошення уповноважує отримувача щодо конкретної активності. |
| users → activity_invitations (invitee_id) | 1 | 0..* | Адресний доступ має лише названий користувач. |
| activities → conversations (activity_id) | 0..1 | 0..1 | Спільний чат діє в межах однієї активності й наслідує її склад. |
| users → conversations (user_low_id) | 0..1 | 0..* | Менший ID є першим співрозмовником особистого чату. |
| users → conversations (user_high_id) | 0..1 | 0..* | Більший ID є другим співрозмовником особистого чату. |
| conversations → messages (conversation_id) | 1 | 0..* | Діалог визначає послідовність повідомлень. |
| users → messages (sender_id) | 1 | 0..* | Автор кожного повідомлення має стабільний ID для видимості та блокування. |
| conversations → conversation_read_states (conversation_id) | 1 | 0..* | Курсор належить одному діалогу й використовує його порядок. |
| users → conversation_read_states (user_id) | 1 | 0..* | Кожна людина має власний прогрес у чаті. |
| messages → conversation_read_states (conversation_id last_read_seq) | 1 | 0..* | Посилання на позицію не дозволяє прихопити номер повідомлення з іншого діалогу. |
| activities → reviews (activity_id) | 1 | 0..* | Факт спільної участі перевіряється для однієї завершеної активності. |
| users → reviews (author_id) | 1 | 0..* | Автор відповідає за відгук і має право подати його один раз. |
| users → reviews (subject_id) | 1 | 0..* | Адресат визначає, чий рейтинг змінить оцінка. |
| users → reports (author_id) | 1 | 0..* | Автор має доступ до статусу власної скарги. |
| users → reports (target_user_id) | 0..1 | 0..* | Для скарги на профіль модератор отримує реальне посилання на акаунт. |
| activities → reports (target_activity_id) | 0..1 | 0..* | Для скарги на активність справа посилається на реальну активність. |
| users → moderation_actions (actor_id) | 1 | 0..* | Для кожної дії відомий уповноважений виконавець. |
| users → moderation_actions (target_user_id) | 0..1 | 0..* | Ціль для блокування чи відновлення акаунта. |
| activities → moderation_actions (target_activity_id) | 0..1 | 0..* | Ціль для приховування, відновлення видимості чи скасування активності. |
| reviews → moderation_actions (target_review_id) | 0..1 | 0..* | Ціль для рішення про видимість відгуку. |
| reports → moderation_actions (target_report_id) | 0..1 | 0..* | Рішення й пояснення стосуються конкретної справи. |
| categories → moderation_actions (target_category_id) | 0..1 | 0..* | Історія зміни довідника категорій має відому ціль. |
| interests → moderation_actions (target_interest_id) | 0..1 | 0..* | Історія зміни довідника інтересів має відому ціль. |
| users → notification_events (actor_id) | 0..1 | 0..* | Виконавець потрібний, щоб перевірити повтор логічної операції. |
| join_requests → notification_events (activity_id applicant_id) | 0..1 | 0..* | Подія вступу чи виходу має конкретну заявку. |
| activities → notification_events (activity_id) | 0..1 | 0..* | Зміни, скасування та участь стосуються однієї активності. |
| messages → notification_events (conversation_id message_seq) | 0..1 | 0..* | Сповіщення про повідомлення веде до позиції в одному чаті. |
| friendships → notification_events (friend_low_id friend_high_id) | 0..1 | 0..* | Запит у друзі пов’язаний із двома кінцями пари. |
| reviews → notification_events (review_id) | 0..1 | 0..* | Новий відгук має одного адресата, визначеного реальним відгуком. |
| notification_events → notifications (event_id) | 1 | 0..* | Одна подія може породити кілька незалежних доставок. |
| users → notifications (recipient_id) | 1 | 0..* | Кожен одержувач має власний стан читання. |
| users → search_history (user_id) | 1 | 0..* | Історію повторює або очищає лише її власник. |
| districts → search_history (district_id) | 0..1 | 0..* | Запит може містити обраний район без точного персонального центру. |
| search_history → search_categories (search_id) | 1 | 0..* | Кілька категорій вибираються в межах одного збереженого запиту. |
| categories → search_categories (category_id) | 1 | 0..* | Канонічний ID зберігає значення фільтра після перейменування. |
| search_history → search_interests (search_id) | 1 | 0..* | Запит людей може зберігати кілька інтересів. |
| interests → search_interests (interest_id) | 1 | 0..* | Посилання на інтерес дозволяє повторити запит без залежності від назви. |
| search_history → search_goals (search_id) | 1 | 0..* | Запит людей може зберігати кілька цілей. |
| goals → search_goals (goal_id) | 1 | 0..* | Посилання на ціль зберігає її ідентичність для повтору. |
| users → sessions (user_id) | 1 | 0..* | Один акаунт може мати кілька незалежно відкличних сесій. |
| users → account_tokens (user_id) | 1 | 0..* | Одноразове посилання змінює лише акаунт, якому його видали. |

Концептуальні M:N зв’язки розкладаються на два 1:N. Профіль обирає інтереси й цілі, набір уподобань містить категорії, користувачі подають заявки та зберігають обране для багатьох активностей, одержувачі отримують багато подій. Дружба й блокування є самозв’язками користувачів з різною симетрією. Заявка має рівно одного автора й активність, підтвердження визначає участь. Для чатів, подій, скарг і модерації альтернативні зв’язки обмежені взаємним виключенням. [PK і FK на діаграмах](ER_DIAGRAM.md)

## Покриття FR-001–FR-048

Таблиці дають джерела даних для цільових сценаріїв. Доставка пошти, мапа, обробка фото, перевірки доступу та інтерфейс є відповідальністю застосунку. Статус і критерії приймання визначає [ТЗ](REQUIREMENTS.md).

| Вимога | Сутності | Як покривається |
| --- | --- | --- |
| FR-001 | users | HTTPS, серверна валідація форми та канонізація адреси |
| FR-002 | users | Перевірка адаптивного хешу й ліміт спроб у сервісі |
| FR-003 | users, sessions | Відкликання і перевірка строку на захищених запитах |
| FR-004 | users, sessions, account_tokens | Доставка одноразового посилання й однакова публічна відповідь |
| FR-005 | users, user_profiles, sessions, account_tokens | Відокремлені публічні проєкції, без секретів у логах |
| FR-006 | users, account_tokens | Підтвердження поточного email за Q02 |
| FR-007 | user_profiles, user_photos, districts, categories, interests, user_interests, goals, user_goals, user_preferences, user_preferred_categories | Кроки анкети оркеструє застосунок, пароль чернетки не зберігається |
| FR-008 | users, user_profiles, user_preferences | Атомарна фіналізація анкети |
| FR-009 | user_profiles | Похідний вік на дату Львова |
| FR-010 | users, user_profiles, user_interests, user_goals, user_preferences, user_preferred_categories, account_tokens | Повторна перевірка особи для зміни облікових даних |
| FR-011 | user_profiles, user_photos, interests, user_interests | Видимість і перевірка медіа в backend |
| FR-012 | user_profiles, activities, join_requests | Історія з фіксованого складу та дозволів |
| FR-013 | reviews | Похідний рейтинг і видимі відгуки |
| FR-014 | user_photos | Дозволені слоти фото за Q03 |
| FR-015 | categories, activities | Поля картки, координати зустрічі, UAH |
| FR-016 | activities, join_requests | Переходи організатора й модератора |
| FR-017 | activities, join_requests | Членство та місткість в одній транзакції |
| FR-018 | activities, join_requests, notification_events | Історія кінцевих станів і події змін |
| FR-019 | categories, activities, join_requests, search_history, search_categories | Український текст, категорії через АБО, інші фільтри через І |
| FR-020 | activities, search_history | Стабільне сортування за полем і ID |
| FR-021 | activities, search_history | Точна відстань від тимчасового центру, включна межа |
| FR-022 | search_history, search_categories, search_interests, search_goals | Повтор фільтрів без координат центру |
| FR-023 | user_profiles, districts, interests, user_interests, goals, user_goals, user_preferences, user_preferred_categories, search_history, search_categories, search_interests, search_goals | Окремий пошук людей з похідним віком |
| FR-024 | user_profiles, user_interests, user_goals, user_preferences, blocked_users | Видимість до фільтрів і лічильників, виключення блоків |
| FR-025 | interests, user_interests, search_history | Відсоток Жаккара для дозволених множин |
| FR-026 | districts, categories, user_preferences, user_preferred_categories, activities, join_requests | Ранжування доступних активностей за уподобаннями |
| FR-027 | interests, user_interests, user_preferences, blocked_users | Виключення власного і заблокованих профілів |
| FR-028 | interests, user_interests | Перетин та об’єднання, порожні множини дають 0% |
| FR-029 | districts, activities | Клієнтська карта з дозволених активностей |
| FR-030 | activities | Маркери використовують спільний фільтр каталогу |
| FR-031 | friendships, blocked_users | Симетрична дружба за канонічною парою |
| FR-032 | activities, favorites | Унікальне обране і повторна перевірка доступу |
| FR-033 | activities, blocked_users, activity_invitations | Адресний доступ за Q05 без резервування місця |
| FR-034 | activities, join_requests, favorites, activity_invitations | Приватні активності виключаються з публічних списків |
| FR-035 | friendships, blocked_users, conversations, messages | Особистий діалог і стан дружби за Q04 |
| FR-036 | activities, join_requests, blocked_users, conversations, messages, conversation_read_states | Груповий доступ з організатора та прийнятої заявки |
| FR-037 | blocked_users, conversations, messages, conversation_read_states | Курсор префікса, доступні повідомлення від інших |
| FR-038 | join_requests, friendships, blocked_users, messages, reviews, notification_events, notifications | Типізовані події й одержувачі за бізнес-правилами |
| FR-039 | notification_events, notifications | Одна доставка на пару подія–одержувач |
| FR-040 | activities, join_requests, blocked_users, reviews | Унікальний відгук після завершення, Q12 |
| FR-041 | reviews, moderation_actions | Середнє лише з видимих оцінок і аудит приховування |
| FR-042 | activities, reports | Реальна ціль скарги та дозволені переходи |
| FR-043 | join_requests, friendships, blocked_users, activity_invitations, messages, conversation_read_states | Напрямлений блок і симетрична перевірка контакту |
| FR-044 | users, moderation_actions, sessions | Службові права, відкликання сесій і аудит |
| FR-045 | categories, interests, moderation_actions | Архівація довідників без зламаних FK |
| FR-046 | activities, reviews, reports, moderation_actions | Обмежена черга модератора, причини й аудит |
| FR-047 | users, activities | Фактичні підсумки SQL |
| FR-048 | users, categories, interests, user_interests, activities, reports | Агрегати реєстрацій, категорій, інтересів, активностей і скарг |
