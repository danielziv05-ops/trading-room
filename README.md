# חדר מסחר (trading-room)

צוות סוכנים ל-Claude Code שבודק רעיונות למסחר יומי: חדשות, סיכויים, סיכונים וספקן, ואז החלטה אחת לכל מניה.
החדר מכין תוכניות בלבד ואף פעם לא שולח הוראה לברוקר.

דורש את הסקילים של [day-trader-skill](https://github.com/Jakeschincariol/day-trader-skill), שמביאים את הנתונים ומחשבים.

## התקנה

```bash
mkdir -p ~/.claude/skills ~/.claude/agents
cp -r skills/trading-room ~/.claude/skills/
cp agents/room-*.md ~/.claude/agents/
```

פותחים סשן חדש וכותבים `/trading-room`, או `/trading-room TSLA AMD` למניות מסוימות.

כדי לראות את הצוות וההחלטות בעמוד, מבקשים "תפתח את חדר המסחר ותעדכן את העמוד". העמוד נוצר כארטיפקט פרטי בחשבון Claude.

התקציב והמגבלות נשמרים ב-`trader/config.json` בתיקיית העבודה, ולא במאגר הזה.

כלי עזר ולימוד, לא ייעוץ פיננסי. רוב הסוחרים היומיים מפסידים כסף.
