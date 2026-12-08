# Generated RTL CSS & Variable-Preserved Translation Patch Snippets

Generated from automated QA audits across the 3 sample fixtures.

## Fixture 1: Urdu (ur.json) + RTL Dashboard (dashboard.html)
- **Report Status**: `FAIL` (QA Score: `29.3/100`, Total Defects: `30`, Patches: `23`)

### RTL CSS & Layout Patch Snippets
- **`DEF-0019` (R07)** — `fixtures/templates/dashboard.html` → `div.dashboard-shell > aside.sidebar`
  ```css
  /* Before */ .sidebar { border-right: 1px solid #e2e8f0; }
  /* After  */ .sidebar { border-inline-end: 1px solid #e2e8f0; }
  ```
- **`DEF-0020` (R07)** — `fixtures/templates/dashboard.html` → `div.dashboard-shell > aside.sidebar`
  ```css
  /* Before */ .sidebar { padding-left: 16px; }
  /* After  */ .sidebar { padding-inline-start: 16px; }
  ```
- **`DEF-0021` (R07)** — `fixtures/templates/dashboard.html` → `div.dashboard-shell > main.content-area`
  ```css
  /* Before */ .content-area { margin-left: 240px; }
  /* After  */ .content-area { margin-inline-start: 240px; }
  ```
- **`DEF-0022` (R07)** — `fixtures/templates/dashboard.html` → `div.dashboard-shell > main.content-area`
  ```css
  /* Before */ .content-area { padding-right: 24px; }
  /* After  */ .content-area { padding-inline-end: 24px; }
  ```
- **`DEF-0023` (R07)** — `fixtures/templates/dashboard.html` → `div.dashboard-shell > main.content-area`
  ```css
  /* Before */ .content-area { text-align: left; }
  /* After  */ .content-area { text-align: start; }
  ```
- **`DEF-0024` (R07)** — `fixtures/templates/dashboard.html` → `div.dashboard-shell > main.content-area > section.metric-card`
  ```css
  /* Before */ .metric-card { border-left: 4px solid #2563eb; }
  /* After  */ .metric-card { border-inline-start: 4px solid #2563eb; }
  ```
- **`DEF-0025` (R07)** — `fixtures/templates/dashboard.html` → `div.dashboard-shell > main.content-area > section.metric-card`
  ```css
  /* Before */ .metric-card { padding-left: 12px; }
  /* After  */ .metric-card { padding-inline-start: 12px; }
  ```
- **`DEF-0026` (R07)** — `fixtures/templates/dashboard.html` → `div.dashboard-shell > main.content-area > header.main-header > button.export-btn[data-i18n="dashboard.header.export_button"]`
  ```css
  /* Before */ style="... padding-right: 14px; ..."
  /* After  */ style="... padding-inline-end: 14px; ..."
  ```
- **`DEF-0027` (R07)** — `fixtures/templates/dashboard.html` → `div.dashboard-shell > main.content-area > header.main-header > button.export-btn[data-i18n="dashboard.header.export_button"]`
  ```css
  /* Before */ style="... margin-left: 12px; ..."
  /* After  */ style="... margin-inline-start: 12px; ..."
  ```
- **`DEF-0028` (R07)** — `fixtures/templates/dashboard.html` → `div.dashboard-shell > main.content-area > section.metric-card`
  ```css
  /* Before */ style="... text-align: left; ..."
  /* After  */ style="... text-align: start; ..."
  ```
- **`DEF-0029` (R08)** — `fixtures/templates/dashboard.html` → `html`
  ```css
  /* Before */ <html lang="ar" dir="rtl">
  /* After  */ <html lang="ur" dir="rtl">
  ```

### Variable-Preserved Translation & i18n Patch Snippets
- **`DEF-0001` (R01)** — `fixtures/locales/ur.json` → `auth.login.forgot_password` (Preserved variables: `none`)
  - Before: `(missing)`
  - After:  `پاس ورڈ بھول گئے؟`
- **`DEF-0002` (R01)** — `fixtures/locales/ur.json` → `checkout.express_pay` (Preserved variables: `none`)
  - Before: `(missing)`
  - After:  `فوری چیک آؤٹ`
- **`DEF-0003` (R01)** — `fixtures/locales/ur.json` → `profile.timezone_label` (Preserved variables: `none`)
  - Before: `(missing)`
  - After:  `ٹائم زون`
- **`DEF-0005` (R02)** — `fixtures/locales/ur.json` → `auth.login.subtitle` (Preserved variables: `{user_name}`)
  - Before: `خوش آمدید، {username}`
  - After:  `خوش آمدید، {user_name}`
- **`DEF-0006` (R04)** — `fixtures/locales/ur.json` → `auth.login.title` (Preserved variables: `none`)
  - Before: `Sign in to your account`
  - After:  `اپنے اکاؤنٹ میں سائن ان کریں`
- **`DEF-0010` (R02)** — `fixtures/locales/ur.json` → `checkout.discount` (Preserved variables: `{percent}`)
  - Before: `رعایت لاگو ہوگئی`
  - After:  `رعایت لاگو ہوگئی ({percent})`
- **`DEF-0012` (R04)** — `fixtures/locales/ur.json` → `checkout.secure_badge` (Preserved variables: `none`)
  - Before: `TODO: translate SSL badge`
  - After:  `256-بٹ SSL سے محفوظ`
- **`DEF-0013` (R04)** — `fixtures/locales/ur.json` → `checkout.title` (Preserved variables: `none`)
  - Before: `Order Summary`
  - After:  `آرڈر کا خلاصہ`
- **`DEF-0015` (R02)** — `fixtures/locales/ur.json` → `dashboard.header.greeting` (Preserved variables: `{user_name}, {count}`)
  - Before: `ہیلو {user_name}، آپ کے پاس {count انتباہات ہیں`
  - After:  `ہیلو {user_name}، آپ کے پاس {count} انتباہات ہیں`
- **`DEF-0016` (R04)** — `fixtures/locales/ur.json` → `dashboard.sidebar.analytics` (Preserved variables: `none`)
  - Before: `Analytics`
  - After:  `تجزیات`
- **`DEF-0018` (R02)** — `fixtures/locales/ur.json` → `profile.two_factor_enabled` (Preserved variables: `{email}`)
  - Before: `{email_addr} کے لیے دو مرحلہ تصدیق فعال ہے`
  - After:  `{email} کے لیے دو مرحلہ تصدیق فعال ہے`
- **`DEF-0030` (R10)** — `fixtures/locales/ur.json` → `dashboard.metrics.monthly_revenue` (Preserved variables: `{currency}, {amount}`)
  - Before: `ماہانہ آمدنی: {currency}{amount}`
  - After:  `ماہانہ آمدنی: ⁦{currency}{amount}⁩`

## Fixture 2: Arabic (ar.yaml) + RTL Profile (profile.html)
- **Report Status**: `FAIL` (QA Score: `40.4/100`, Total Defects: `23`, Patches: `19`)

### RTL CSS & Layout Patch Snippets
- **`DEF-0011` (R08)** — `fixtures/templates/profile.html` → `header.profile-header > img.avatar-badge`
  ```css
  /* Before */ .avatar-badge { float: right; }
  /* After  */ .avatar-badge { float: inline-end; }
  ```
- **`DEF-0012` (R08)** — `fixtures/templates/profile.html` → `header.profile-header > span.status-pill`
  ```css
  /* Before */ .status-pill { float: left; }
  /* After  */ .status-pill { float: inline-start; }
  ```
- **`DEF-0013` (R08)** — `fixtures/templates/profile.html` → `header.profile-header > button.notification-bell[data-i18n="profile.unread_notifications"]`
  ```css
  /* Before */ .notification-bell { right: 20px; }
  /* After  */ .notification-bell { inset-inline-end: 20px; }
  ```
- **`DEF-0014` (R08)** — `fixtures/templates/profile.html` → `main > a.back-link`
  ```css
  /* Before */ .back-link { left: 12px; }
  /* After  */ .back-link { inset-inline-start: 12px; }
  ```
- **`DEF-0015` (R08)** — `fixtures/templates/profile.html` → `.raw-ltr-block`
  ```css
  /* Before */ .raw-ltr-block { direction: ltr; }
  /* After  */ .raw-ltr-block { direction: inherit; /* isolate LTR tokens via <bdi> */ }
  ```
- **`DEF-0016` (R08)** — `fixtures/templates/profile.html` → `main > div.security-note[data-i18n="profile.two_factor_enabled"]`
  ```css
  /* Before */ style="... float: left; ..."
  /* After  */ style="... float: inline-start; ..."
  ```
- **`DEF-0017` (R08)** — `fixtures/templates/profile.html` → `main > div.security-note[data-i18n="profile.two_factor_enabled"]`
  ```css
  /* Before */ style="... left: 8px; ..."
  /* After  */ style="... inset-inline-start: 8px; ..."
  ```
- **`DEF-0018` (R08)** — `fixtures/templates/profile.html` → `main > p.contact-line`
  ```html
  <!-- Before --> Support contact: security@globalpay.example / +92-300-5550199
  <!-- After  --> Support contact: <bdi>security@globalpay.example</bdi> / <bdi>+92-300-5550199</bdi>
  ```
- **`DEF-0019` (R08)** — `fixtures/templates/profile.html` → `main > a.back-link`
  ```css
  /* Before */ →
  /* After  */ html[dir="rtl"] .back-link .arrow-icon { display: inline-block; transform: scaleX(-1); }
  ```
- **`DEF-0020` (R08)** — `fixtures/templates/profile.html` → `html`
  ```css
  /* Before */ <html lang="ur" dir="rtl">
  /* After  */ <html lang="ar" dir="rtl">
  ```

### Variable-Preserved Translation & i18n Patch Snippets
- **`DEF-0001` (R01)** — `fixtures/locales/ar.yaml` → `checkout.secure_badge` (Preserved variables: `none`)
  - Before: `(missing)`
  - After:  `مؤمّن بتشفير SSL 256-بت`
- **`DEF-0002` (R01)** — `fixtures/locales/ar.yaml` → `dashboard.header.export_button` (Preserved variables: `none`)
  - Before: `(missing)`
  - After:  `تصدير`
- **`DEF-0003` (R01)** — `fixtures/locales/ar.yaml` → `profile.two_factor_enabled` (Preserved variables: `{email}`)
  - Before: `(missing)`
  - After:  `تم تفعيل المصادقة الثنائية للبريد {email}`
- **`DEF-0006` (R03)** — `fixtures/locales/ar.yaml` → `cart.items_count` (Preserved variables: `{count}`)
  - Before: `{"one": "عنصر واحد في السلة ({count})", "few": "{count} عناصر في السلة"}`
  - After:  `{"zero": "السلة فارغة ({count} عنصر)", "one": "عنصر واحد في السلة ({count})", "two": "عنصران في السلة ({count})", "few": "{count} عناصر في السلة", "many": "{count} عنصرًا في السلة", "other": "{count} عنصر في السلة"}`
- **`DEF-0008` (R03)** — `fixtures/locales/ar.yaml` → `dashboard.metrics.active_users` (Preserved variables: `{count}`)
  - Before: `{"one": "{count} مستخدم نشط", "other": "{count} مستخدمًا نشطًا"}`
  - After:  `{"zero": "لا يوجد مستخدمون نشطون ({count})", "one": "مستخدم نشط واحد ({count})", "two": "مستخدمان نشطان ({count})", "few": "{count} مستخدمين نشطين", "many": "{count} مستخدمًا نشطًا", "other": "{count} مستخدم نشط"}`
- **`DEF-0010` (R03)** — `fixtures/locales/ar.yaml` → `profile.unread_notifications` (Preserved variables: `{count}`)
  - Before: `{"one": "لديك إشعار واحد غير مقروء ({count})", "two": "لديك إشعاران غير مقروءين ({count})", "other": "لديك {count} إشعارًا غير مقروء"}`
  - After:  `{"zero": "لا توجد إشعارات غير مقروءة ({count})", "one": "لديك إشعار واحد غير مقروء ({count})", "two": "لديك إشعاران غير مقروءان ({count})", "few": "لديك {count} إشعارات غير مقروءة", "many": "لديك {count} إشعارًا غير مقروء", "other": "لديك {count} إشعار غير مقروء"}`
- **`DEF-0021` (R10)** — `fixtures/templates/profile.html` → `header.profile-header > span.status-pill` (Preserved variables: `none`)
  - Before: `<span>Active</span>`
  - After:  `<span data-i18n="profile.active">Active</span>`
- **`DEF-0022` (R10)** — `fixtures/templates/profile.html` → `main > p.contact-line` (Preserved variables: `none`)
  - Before: `<p>Support contact: security@globalpay.example / +92-300-5550199</p>`
  - After:  `<p data-i18n="profile.support_contact">Support contact: security@globalpay.example / +92-300-5550199</p>`
- **`DEF-0023` (R10)** — `fixtures/locales/ar.yaml` → `dashboard.metrics.monthly_revenue` (Preserved variables: `{currency}, {amount}`)
  - Before: `الإيرادات الشهرية: {currency}{amount}`
  - After:  `الإيرادات الشهرية: ⁦{currency}{amount}⁩`

## Fixture 3: German (de.json) + Checkout Expansion (checkout.html)
- **Report Status**: `FAIL` (QA Score: `48.8/100`, Total Defects: `14`, Patches: `14`)

### RTL CSS & Layout Patch Snippets
- **`DEF-0010` (R09)** — `fixtures/templates/checkout.html` → `main.checkout-page > section.billing-card`
  ```css
  /* Before */ .billing-card { width: 220px; }
  /* After  */ .billing-card { min-width: 220px; width: auto; max-width: 100%; padding-inline: 16px; white-space: normal; overflow-wrap: anywhere; }
  ```
- **`DEF-0011` (R09)** — `fixtures/templates/checkout.html` → `main.checkout-page > div.checkout-actions > button.btn-pay[data-i18n="checkout.pay_now"]`
  ```css
  /* Before */ .btn-pay { width: 110px; }
  /* After  */ .btn-pay { min-width: 110px; width: auto; max-width: 100%; padding-inline: 16px; white-space: normal; overflow-wrap: anywhere; }
  ```
- **`DEF-0012` (R09)** — `fixtures/templates/checkout.html` → `main.checkout-page > div.coupon-row > button.btn-coupon[data-i18n="checkout.apply_coupon"]`
  ```css
  /* Before */ .btn-coupon { width: 85px; }
  /* After  */ .btn-coupon { min-width: 85px; width: auto; max-width: 100%; padding-inline: 16px; white-space: normal; overflow-wrap: anywhere; }
  ```
- **`DEF-0013` (R09)** — `fixtures/templates/checkout.html` → `main.checkout-page > div.checkout-actions > button.express-pill[data-i18n="checkout.express_pay"]`
  ```css
  /* Before */ .express-pill { max-width: 140px; }
  /* After  */ .express-pill { min-width: 140px; width: auto; max-width: 100%; padding-inline: 16px; white-space: normal; overflow-wrap: anywhere; }
  ```
- **`DEF-0014` (R09)** — `fixtures/templates/checkout.html` → `main.checkout-page > span.ssl-badge[data-i18n="checkout.secure_badge"]`
  ```css
  /* Before */ style="... width: 150px; ..."
  /* After  */ style="... min-width: 150px; width: auto; max-width: 100%; padding-inline: 16px; white-space: normal; overflow-wrap: anywhere; ..."
  ```

### Variable-Preserved Translation & i18n Patch Snippets
- **`DEF-0001` (R05)** — `fixtures/locales/de.json` → `auth.login.forgot_password` (Preserved variables: `none`)
  - Before: `Haben Sie Ihr persönliches Passwort vergessen?`
  - After:  `Passwort vergessen?`
- **`DEF-0002` (R05)** — `fixtures/locales/de.json` → `checkout.apply_coupon` (Preserved variables: `none`)
  - Before: `Gutscheincode anwenden`
  - After:  `Nutzen`
- **`DEF-0003` (R05)** — `fixtures/locales/de.json` → `checkout.card_title` (Preserved variables: `none`)
  - Before: `Rechnungs- und Zahlungsinformationen`
  - After:  `Rechnungsdaten`
- **`DEF-0004` (R05)** — `fixtures/locales/de.json` → `checkout.express_pay` (Preserved variables: `none`)
  - Before: `Schnellkauf ohne Umwege abschließen`
  - After:  `Expresskauf`
- **`DEF-0005` (R05)** — `fixtures/locales/de.json` → `checkout.pay_now` (Preserved variables: `none`)
  - Before: `Jetzt kostenpflichtig bezahlen`
  - After:  `Bezahlen`
- **`DEF-0006` (R05)** — `fixtures/locales/de.json` → `checkout.secure_badge` (Preserved variables: `none`)
  - Before: `Mit 256-Bit-SSL-Verschlüsselung abgesichert`
  - After:  `SSL-gesichert`
- **`DEF-0007` (R05)** — `fixtures/locales/de.json` → `dashboard.header.export_button` (Preserved variables: `none`)
  - Before: `Berichtsdaten herunterladen`
  - After:  `Exportieren`
- **`DEF-0008` (R05)** — `fixtures/locales/de.json` → `dashboard.sidebar.settings` (Preserved variables: `none`)
  - Before: `Kontoeinstellungen und Datenschutz`
  - After:  `Einstellungen`
- **`DEF-0009` (R05)** — `fixtures/locales/de.json` → `profile.save_changes` (Preserved variables: `none`)
  - Before: `Änderungen dauerhaft speichern`
  - After:  `Speichern`
