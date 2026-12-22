const translations = {
  he: {
    connecting: 'מתחבר', connectingCodex: 'מתחבר לקודקס', loading: 'טוען שיחות',
    usbConnected: 'מקלדת מחוברת', usbDisconnected: 'מקלדת מנותקת', unavailable: 'לא מחובר',
    statusAria: 'מצב קודקס', lightsAria: 'תאורת המקלדת', knob: 'חוגה',
    brightness: 'בהירות', lockUnknown: 'מקשים —', locked: '🔒 מקשים נעולים', unlocked: 'מקשים פעילים',
    sessions: 'שיחות', codexSessions: 'שיחות קודקס', session: 'שיחת Codex',
    noSessions: 'אין משימות פעילות או תוצאות שלא נקראו.', open: 'פתיחה ↗',
    idle: 'ממתין', idleMuted: 'ממתין · תאורה כבויה', working: 'קודקס עובד', question: 'ממתין לתשובה', done: 'תוצאות מוכנות',
    error: 'נדרשת תשומת לב', offline: 'קודקס לא זמין',
    threadWorking: 'בעבודה', threadDone: 'מוכן לקריאה', threadError: 'שגיאה',
    summary: '{active} בעבודה · {unread} ממתינות לקריאה',
    language: 'שפה', orientation: 'כיוון המקלדת', knobLeft: 'חוגה משמאל', knobRight: 'חוגה מימין',
    permission: 'בקשת הרשאה', questionFromCodex: 'שאלה מקודקס', answerNeeded: 'נדרשת תשובה',
    technical: 'פרטי הפעולה', confirmPersistent: 'לאשר את הבחירה המתמשכת?',
    confirm: 'אישור', cancel: 'ביטול', freeText: 'תשובה חופשית', placeholder: 'כתוב תשובה…', send: 'שליחה',
    openCodex: 'פתח ב־Codex ↗', expired: 'השאלה כבר נענתה או פגה.', failed: 'לא ניתן לבצע את הפעולה כרגע.',
    leftKey: 'מקש שמאל', centerKey: 'מקש אמצע', rightKey: 'מקש ימין', hold: 'לחיצה ממושכת 1.5 שניות',
    queue: '{count} נוספות בתור', openOriginal: 'פתח את השיחה המקורית כדי לענות.',
    padLockedTitle: 'המקלדת נעולה', padLockedBody: 'לחץ על החוגה לשחרור, או בחר תשובה בחלון.',
    selectHere: 'בחר תשובה בחלון.', selectPhysical: 'בחר בחלון או לחץ על המקש בצבע המתאים.',
  },
  en: {
    connecting: 'Connecting', connectingCodex: 'Connecting to Codex', loading: 'Loading sessions',
    usbConnected: 'Keyboard connected', usbDisconnected: 'Keyboard disconnected', unavailable: 'Disconnected',
    statusAria: 'Codex status', lightsAria: 'Keyboard lighting', knob: 'Dial',
    brightness: 'Brightness', lockUnknown: 'Keys —', locked: '🔒 Keys locked', unlocked: 'Keys active',
    sessions: 'Sessions', codexSessions: 'Codex sessions', session: 'Codex session',
    noSessions: 'No active sessions or unread results.', open: 'Open ↗',
    idle: 'Ready', idleMuted: 'Ready · Lights off', working: 'Codex is working', question: 'Waiting for you', done: 'Results ready',
    error: 'Attention needed', offline: 'Codex unavailable',
    threadWorking: 'Working', threadDone: 'Ready to read', threadError: 'Error',
    summary: '{active} working · {unread} unread',
    language: 'Language', orientation: 'Keyboard orientation', knobLeft: 'Dial on left', knobRight: 'Dial on right',
    permission: 'Permission request', questionFromCodex: 'Question from Codex', answerNeeded: 'Answer required',
    technical: 'Action details', confirmPersistent: 'Confirm this ongoing permission?',
    confirm: 'Confirm', cancel: 'Cancel', freeText: 'Free-text answer', placeholder: 'Type an answer…', send: 'Send',
    openCodex: 'Open in Codex ↗', expired: 'This question has already been answered or expired.', failed: 'The operation could not be completed.',
    leftKey: 'Left key', centerKey: 'Middle key', rightKey: 'Right key', hold: 'Hold for 1.5 seconds',
    queue: '{count} more waiting', openOriginal: 'Open the original conversation to answer.',
    padLockedTitle: 'Keyboard locked', padLockedBody: 'Press the dial to unlock, or choose an answer in this window.',
    selectHere: 'Choose an answer in the window.', selectPhysical: 'Choose here or press the matching colored key.',
  },
};

let interfaceLanguage = 'he';
function tr(key, variables = {}) {
  const template = translations[interfaceLanguage][key] ?? translations.en[key] ?? key;
  return template.replace(/\{(\w+)\}/g, (_, name) => String(variables[name] ?? ''));
}

function applyLanguage(language) {
  const next = language === 'en' ? 'en' : 'he';
  const changed = interfaceLanguage !== next;
  interfaceLanguage = next;
  document.documentElement.lang = next;
  document.documentElement.dir = next === 'he' ? 'rtl' : 'ltr';
  document.querySelectorAll('[data-i18n]').forEach(element => {
    element.textContent = tr(element.dataset.i18n);
  });
  document.querySelectorAll('[data-i18n-aria]').forEach(element => {
    element.setAttribute('aria-label', tr(element.dataset.i18nAria));
  });
  document.querySelectorAll('[data-i18n-placeholder]').forEach(element => {
    element.placeholder = tr(element.dataset.i18nPlaceholder);
  });
  return changed;
}
