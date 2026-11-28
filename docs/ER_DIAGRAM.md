# ER-діаграми LinkUp

Кратності відтворюють кандидатну [логічну модель](DATABASE_LOGICAL.md). PK і FK позначають колонки, підпис ребра об’єднує колонки одного складеного FK. Пунктир — неідентифікуючий зв’язок, суцільна лінія — FK входить до PK дочірньої таблиці. Діаграми деталізації показують підмножини загальних зв’язків. Для альтернативних посилань у чаті, скарзі, модерації та події видима окрема кратність 0..1, а правило XOR описано в тексті.

## Загальна діаграма

```mermaid
erDiagram
    USERS ||--o| USER_PROFILES : "user_id"
    USER_PROFILES ||--o{ USER_PHOTOS : "user_id"
    USER_PROFILES ||--o{ USER_INTERESTS : "user_id"
    INTERESTS ||--o{ USER_INTERESTS : "interest_id"
    USER_PROFILES ||--o{ USER_GOALS : "user_id"
    GOALS ||--o{ USER_GOALS : "goal_id"
    USER_PROFILES ||--o| USER_PREFERENCES : "user_id"
    DISTRICTS |o..o{ USER_PREFERENCES : "district_id"
    USER_PREFERENCES ||--o{ USER_PREFERRED_CATEGORIES : "user_id"
    CATEGORIES ||--o{ USER_PREFERRED_CATEGORIES : "category_id"
    USERS ||..o{ ACTIVITIES : "host_id"
    CATEGORIES ||..o{ ACTIVITIES : "category_id"
    DISTRICTS |o..o{ ACTIVITIES : "district_id"
    ACTIVITIES ||--o{ JOIN_REQUESTS : "activity_id"
    USERS ||--o{ JOIN_REQUESTS : "user_id"
    USERS ||--o{ FRIENDSHIPS : "user_low_id"
    USERS ||--o{ FRIENDSHIPS : "user_high_id"
    USERS ||--o{ FAVORITES : "user_id"
    ACTIVITIES ||--o{ FAVORITES : "activity_id"
    USERS ||--o{ BLOCKED_USERS : "blocker_id"
    USERS ||--o{ BLOCKED_USERS : "blocked_id"
    ACTIVITIES ||--o{ ACTIVITY_INVITATIONS : "activity_id"
    USERS ||--o{ ACTIVITY_INVITATIONS : "invitee_id"
    ACTIVITIES |o..o| CONVERSATIONS : "activity_id"
    USERS |o..o{ CONVERSATIONS : "user_low_id"
    USERS |o..o{ CONVERSATIONS : "user_high_id"
    CONVERSATIONS ||--o{ MESSAGES : "conversation_id"
    USERS ||..o{ MESSAGES : "sender_id"
    CONVERSATIONS ||--o{ CONVERSATION_READ_STATES : "conversation_id"
    USERS ||--o{ CONVERSATION_READ_STATES : "user_id"
    MESSAGES ||..o{ CONVERSATION_READ_STATES : "conversation_id + last_read_seq"
    ACTIVITIES ||..o{ REVIEWS : "activity_id"
    USERS ||..o{ REVIEWS : "author_id"
    USERS ||..o{ REVIEWS : "subject_id"
    USERS ||..o{ REPORTS : "author_id"
    USERS |o..o{ REPORTS : "target_user_id"
    ACTIVITIES |o..o{ REPORTS : "target_activity_id"
    USERS ||..o{ MODERATION_ACTIONS : "actor_id"
    USERS |o..o{ MODERATION_ACTIONS : "target_user_id"
    ACTIVITIES |o..o{ MODERATION_ACTIONS : "target_activity_id"
    REVIEWS |o..o{ MODERATION_ACTIONS : "target_review_id"
    REPORTS |o..o{ MODERATION_ACTIONS : "target_report_id"
    CATEGORIES |o..o{ MODERATION_ACTIONS : "target_category_id"
    INTERESTS |o..o{ MODERATION_ACTIONS : "target_interest_id"
    USERS |o..o{ NOTIFICATION_EVENTS : "actor_id"
    JOIN_REQUESTS |o..o{ NOTIFICATION_EVENTS : "activity_id + applicant_id"
    ACTIVITIES |o..o{ NOTIFICATION_EVENTS : "activity_id"
    MESSAGES |o..o{ NOTIFICATION_EVENTS : "conversation_id + message_seq"
    FRIENDSHIPS |o..o{ NOTIFICATION_EVENTS : "friend_low_id + friend_high_id"
    REVIEWS |o..o{ NOTIFICATION_EVENTS : "review_id"
    NOTIFICATION_EVENTS ||--o{ NOTIFICATIONS : "event_id"
    USERS ||--o{ NOTIFICATIONS : "recipient_id"
    USERS ||..o{ SEARCH_HISTORY : "user_id"
    DISTRICTS |o..o{ SEARCH_HISTORY : "district_id"
    SEARCH_HISTORY ||--o{ SEARCH_CATEGORIES : "search_id"
    CATEGORIES ||--o{ SEARCH_CATEGORIES : "category_id"
    SEARCH_HISTORY ||--o{ SEARCH_INTERESTS : "search_id"
    INTERESTS ||--o{ SEARCH_INTERESTS : "interest_id"
    SEARCH_HISTORY ||--o{ SEARCH_GOALS : "search_id"
    GOALS ||--o{ SEARCH_GOALS : "goal_id"
    USERS ||..o{ SESSIONS : "user_id"
    USERS ||..o{ ACCOUNT_TOKENS : "user_id"
    USERS {
        id id PK
    }
    USER_PROFILES {
        id user_id PK, FK
    }
    USER_PHOTOS {
        id user_id PK, FK
        int slot PK
    }
    DISTRICTS {
        id id PK
    }
    CATEGORIES {
        id id PK
    }
    INTERESTS {
        id id PK
    }
    USER_INTERESTS {
        id user_id PK, FK
        id interest_id PK, FK
    }
    GOALS {
        id id PK
    }
    USER_GOALS {
        id user_id PK, FK
        id goal_id PK, FK
    }
    USER_PREFERENCES {
        id user_id PK, FK
        id district_id FK
    }
    USER_PREFERRED_CATEGORIES {
        id user_id PK, FK
        id category_id PK, FK
    }
    ACTIVITIES {
        id id PK
        id host_id FK
        id category_id FK
        id district_id FK
    }
    JOIN_REQUESTS {
        id activity_id PK, FK
        id user_id PK, FK
    }
    FRIENDSHIPS {
        id user_low_id PK, FK
        id user_high_id PK, FK
    }
    FAVORITES {
        id user_id PK, FK
        id activity_id PK, FK
    }
    BLOCKED_USERS {
        id blocker_id PK, FK
        id blocked_id PK, FK
    }
    ACTIVITY_INVITATIONS {
        id activity_id PK, FK
        id invitee_id PK, FK
    }
    CONVERSATIONS {
        id id PK
        id activity_id FK
        id user_low_id FK
        id user_high_id FK
    }
    MESSAGES {
        id conversation_id PK, FK
        id seq PK
        id sender_id FK
    }
    CONVERSATION_READ_STATES {
        id conversation_id PK, FK
        id user_id PK, FK
        id last_read_seq FK
    }
    REVIEWS {
        id id PK
        id activity_id FK
        id author_id FK
        id subject_id FK
    }
    REPORTS {
        id id PK
        id author_id FK
        id target_user_id FK
        id target_activity_id FK
    }
    MODERATION_ACTIONS {
        id id PK
        id actor_id FK
        id target_user_id FK
        id target_activity_id FK
        id target_review_id FK
        id target_report_id FK
        id target_category_id FK
        id target_interest_id FK
    }
    NOTIFICATION_EVENTS {
        id id PK
        id actor_id FK
        id activity_id FK
        id applicant_id FK
        id conversation_id FK
        id message_seq FK
        id friend_low_id FK
        id friend_high_id FK
        id review_id FK
    }
    NOTIFICATIONS {
        id event_id PK, FK
        id recipient_id PK, FK
    }
    SEARCH_HISTORY {
        id id PK
        id user_id FK
        id district_id FK
    }
    SEARCH_CATEGORIES {
        id search_id PK, FK
        id category_id PK, FK
    }
    SEARCH_INTERESTS {
        id search_id PK, FK
        id interest_id PK, FK
    }
    SEARCH_GOALS {
        id search_id PK, FK
        id goal_id PK, FK
    }
    SESSIONS {
        id id PK
        id user_id FK
    }
    ACCOUNT_TOKENS {
        id id PK
        id user_id FK
    }
```

## Користувачі та інтереси

```mermaid
erDiagram
    USERS ||--o| USER_PROFILES : "user_id"
    USER_PROFILES ||--o{ USER_PHOTOS : "user_id"
    USER_PROFILES ||--o{ USER_INTERESTS : "user_id"
    INTERESTS ||--o{ USER_INTERESTS : "interest_id"
    USER_PROFILES ||--o{ USER_GOALS : "user_id"
    GOALS ||--o{ USER_GOALS : "goal_id"
    USER_PROFILES ||--o| USER_PREFERENCES : "user_id"
    DISTRICTS |o..o{ USER_PREFERENCES : "district_id"
    USER_PREFERENCES ||--o{ USER_PREFERRED_CATEGORIES : "user_id"
    CATEGORIES ||--o{ USER_PREFERRED_CATEGORIES : "category_id"
    USERS ||..o{ SESSIONS : "user_id"
    USERS ||..o{ ACCOUNT_TOKENS : "user_id"
    USERS {
        id id PK
        code status
        instant created_at
    }
    USER_PROFILES {
        id user_id PK, FK
    }
    USER_PHOTOS {
        id user_id PK, FK
        int slot PK
    }
    DISTRICTS {
        id id PK
    }
    CATEGORIES {
        id id PK
    }
    INTERESTS {
        id id PK
    }
    USER_INTERESTS {
        id user_id PK, FK
        id interest_id PK, FK
    }
    GOALS {
        id id PK
    }
    USER_GOALS {
        id user_id PK, FK
        id goal_id PK, FK
    }
    USER_PREFERENCES {
        id user_id PK, FK
        id district_id FK
    }
    USER_PREFERRED_CATEGORIES {
        id user_id PK, FK
        id category_id PK, FK
    }
    SESSIONS {
        id id PK
        id user_id FK
    }
    ACCOUNT_TOKENS {
        id id PK
        id user_id FK
        code kind
    }
```

## Активності та участь

```mermaid
erDiagram
    USERS ||..o{ ACTIVITIES : "host_id"
    CATEGORIES ||..o{ ACTIVITIES : "category_id"
    DISTRICTS |o..o{ ACTIVITIES : "district_id"
    ACTIVITIES ||--o{ JOIN_REQUESTS : "activity_id"
    USERS ||--o{ JOIN_REQUESTS : "user_id"
    ACTIVITIES ||--o{ ACTIVITY_INVITATIONS : "activity_id"
    USERS ||--o{ ACTIVITY_INVITATIONS : "invitee_id"
    USERS {
        id id PK
        code status
        instant created_at
    }
    DISTRICTS {
        id id PK
    }
    CATEGORIES {
        id id PK
    }
    ACTIVITIES {
        id id PK
        id host_id FK
        id category_id FK
        id district_id FK
        int capacity
        code visibility
        code status
        instant created_at
    }
    JOIN_REQUESTS {
        id activity_id PK, FK
        id user_id PK, FK
        code status
        instant created_at
    }
    ACTIVITY_INVITATIONS {
        id activity_id PK, FK
        id invitee_id PK, FK
        instant created_at
    }
```

## Соціальні зв’язки

```mermaid
erDiagram
    USERS ||..o{ ACTIVITIES : "host_id"
    USERS ||--o{ FRIENDSHIPS : "user_low_id"
    USERS ||--o{ FRIENDSHIPS : "user_high_id"
    USERS ||--o{ FAVORITES : "user_id"
    ACTIVITIES ||--o{ FAVORITES : "activity_id"
    USERS ||--o{ BLOCKED_USERS : "blocker_id"
    USERS ||--o{ BLOCKED_USERS : "blocked_id"
    ACTIVITIES ||--o{ ACTIVITY_INVITATIONS : "activity_id"
    USERS ||--o{ ACTIVITY_INVITATIONS : "invitee_id"
    USERS {
        id id PK
        code status
        instant created_at
    }
    ACTIVITIES {
        id id PK
        id host_id FK
        id category_id FK
        id district_id FK
        int capacity
        code visibility
        code status
        instant created_at
    }
    FRIENDSHIPS {
        id user_low_id PK, FK
        id user_high_id PK, FK
        code status
    }
    FAVORITES {
        id user_id PK, FK
        id activity_id PK, FK
        instant created_at
    }
    BLOCKED_USERS {
        id blocker_id PK, FK
        id blocked_id PK, FK
        instant created_at
    }
    ACTIVITY_INVITATIONS {
        id activity_id PK, FK
        id invitee_id PK, FK
        instant created_at
    }
```

## Чати та повідомлення

```mermaid
erDiagram
    USERS ||..o{ ACTIVITIES : "host_id"
    ACTIVITIES ||--o{ JOIN_REQUESTS : "activity_id"
    USERS ||--o{ JOIN_REQUESTS : "user_id"
    USERS ||--o{ FRIENDSHIPS : "user_low_id"
    USERS ||--o{ FRIENDSHIPS : "user_high_id"
    ACTIVITIES |o..o| CONVERSATIONS : "activity_id"
    USERS |o..o{ CONVERSATIONS : "user_low_id"
    USERS |o..o{ CONVERSATIONS : "user_high_id"
    CONVERSATIONS ||--o{ MESSAGES : "conversation_id"
    USERS ||..o{ MESSAGES : "sender_id"
    CONVERSATIONS ||--o{ CONVERSATION_READ_STATES : "conversation_id"
    USERS ||--o{ CONVERSATION_READ_STATES : "user_id"
    MESSAGES ||..o{ CONVERSATION_READ_STATES : "conversation_id + last_read_seq"
    USERS |o..o{ NOTIFICATION_EVENTS : "actor_id"
    JOIN_REQUESTS |o..o{ NOTIFICATION_EVENTS : "activity_id + applicant_id"
    ACTIVITIES |o..o{ NOTIFICATION_EVENTS : "activity_id"
    MESSAGES |o..o{ NOTIFICATION_EVENTS : "conversation_id + message_seq"
    FRIENDSHIPS |o..o{ NOTIFICATION_EVENTS : "friend_low_id + friend_high_id"
    NOTIFICATION_EVENTS ||--o{ NOTIFICATIONS : "event_id"
    USERS ||--o{ NOTIFICATIONS : "recipient_id"
    USERS {
        id id PK
        code status
        instant created_at
    }
    ACTIVITIES {
        id id PK
        id host_id FK
        id category_id FK
        id district_id FK
        int capacity
        code visibility
        code status
        instant created_at
    }
    JOIN_REQUESTS {
        id activity_id PK, FK
        id user_id PK, FK
        code status
        instant created_at
    }
    FRIENDSHIPS {
        id user_low_id PK, FK
        id user_high_id PK, FK
        code status
    }
    CONVERSATIONS {
        id id PK
        id activity_id FK
        id user_low_id FK
        id user_high_id FK
        instant created_at
    }
    MESSAGES {
        id conversation_id PK, FK
        id seq PK
        id sender_id FK
        instant created_at
    }
    CONVERSATION_READ_STATES {
        id conversation_id PK, FK
        id user_id PK, FK
        id last_read_seq FK
    }
    NOTIFICATION_EVENTS {
        id id PK
        code kind
        id actor_id FK
        id activity_id FK
        id applicant_id FK
        id conversation_id FK
        id message_seq FK
        id friend_low_id FK
        id friend_high_id FK
        id review_id FK
        instant created_at
    }
    NOTIFICATIONS {
        id event_id PK, FK
        id recipient_id PK, FK
    }
```

## Рейтинги та модерація

```mermaid
erDiagram
    USERS ||..o{ ACTIVITIES : "host_id"
    CATEGORIES ||..o{ ACTIVITIES : "category_id"
    ACTIVITIES ||--o{ JOIN_REQUESTS : "activity_id"
    USERS ||--o{ JOIN_REQUESTS : "user_id"
    ACTIVITIES ||..o{ REVIEWS : "activity_id"
    USERS ||..o{ REVIEWS : "author_id"
    USERS ||..o{ REVIEWS : "subject_id"
    USERS ||..o{ REPORTS : "author_id"
    USERS |o..o{ REPORTS : "target_user_id"
    ACTIVITIES |o..o{ REPORTS : "target_activity_id"
    USERS ||..o{ MODERATION_ACTIONS : "actor_id"
    USERS |o..o{ MODERATION_ACTIONS : "target_user_id"
    ACTIVITIES |o..o{ MODERATION_ACTIONS : "target_activity_id"
    REVIEWS |o..o{ MODERATION_ACTIONS : "target_review_id"
    REPORTS |o..o{ MODERATION_ACTIONS : "target_report_id"
    CATEGORIES |o..o{ MODERATION_ACTIONS : "target_category_id"
    INTERESTS |o..o{ MODERATION_ACTIONS : "target_interest_id"
    USERS {
        id id PK
        code status
        instant created_at
    }
    CATEGORIES {
        id id PK
    }
    INTERESTS {
        id id PK
    }
    ACTIVITIES {
        id id PK
        id host_id FK
        id category_id FK
        id district_id FK
        int capacity
        code visibility
        code status
        instant created_at
    }
    JOIN_REQUESTS {
        id activity_id PK, FK
        id user_id PK, FK
        code status
        instant created_at
    }
    REVIEWS {
        id id PK
        id activity_id FK
        id author_id FK
        id subject_id FK
        int rating
        instant created_at
    }
    REPORTS {
        id id PK
        id author_id FK
        id target_user_id FK
        id target_activity_id FK
        code status
        instant created_at
    }
    MODERATION_ACTIONS {
        id id PK
        id actor_id FK
        id target_user_id FK
        id target_activity_id FK
        id target_review_id FK
        id target_report_id FK
        id target_category_id FK
        id target_interest_id FK
        instant created_at
    }
```

Склад групового чату походить із прийнятих заявок та організатора. Особистий чат має канонічну пару користувачів, тому два ребра до USERS відображають різні ролі. UNIQUE для однієї activity_id або пари особистого чату доповнює PK. Відгук перевіряє склад за транзакційним правилом, включно з організатором. Цей похідний зв’язок не представлений окремим FK. [Правила цілісності](DATA_INTEGRITY.md)
