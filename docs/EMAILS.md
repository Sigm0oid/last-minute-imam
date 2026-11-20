# Email drafts

Short and plain on purpose. Fill in the parts in <angle brackets>.

---

## 1. Reply to a takedown or correction request

**Subject:** Re: <their subject>

Wa alaikum assalam,

Thank you for letting me know. I've <taken the script down / fixed the mistake> just now: <link>. Sorry about that. If anything else needs changing, just reply here.

Hamza

---

## 2. Newsletter welcome email (free subscribers)

Set this as the welcome email in Buttondown.

**Subject:** Welcome to Last-Minute Imam

Assalamu alaikum,

Thank you for signing up. Every Thursday you'll get the new khutbah scripts, ready for Friday:

- the usual opening,
- the first khutbah in short, simple bullets,
- the second khutbah with duas,
- and a ~10-minute short version if you're tight on time.

Each script is based on a recent khutbah by a trusted speaker, with a link to the original talk. The Quran text is taken from Quran.com, but please read the Arabic once before you deliver it. If you spot a mistake, just reply to this email.

Here's the latest one to start with: <link>

May Allah make it easy for you on the minbar.

Hamza
Last-Minute Imam

---

## 3. Supporter welcome email

Send it as an automation for the `supporter` tag in Buttondown, or as the Lemon Squeezy receipt note.

**Subject:** JazakAllahu khayran for supporting Last-Minute Imam

Assalamu alaikum,

Thank you for becoming a supporter. Your support keeps the scripts free for everyone else, and it helps me add more speakers.

From this Thursday, your email will include print-ready PDFs of the full and short versions. The PDF links work for 14 days, so download them if you want to keep them.

You can manage or cancel your subscription any time here: <Lemon Squeezy customer portal link>

If there's a topic you'd like for an upcoming Jumu'ah, reply and tell me.

Hamza

---

## 4. Masjid plan welcome email

**Subject:** Welcome, <masjid name>

Assalamu alaikum,

JazakumAllahu khayran for joining the Masjid plan. To set up your PDFs, please reply with:

1. The masjid name as you want it shown on the PDF.
2. Your opening and closing duas, if they're different from ours.
3. The emails of up to 5 khateebs who should get the Thursday email.
4. Any language you'd like a translation in (French, Arabic, Urdu...).

Once I have these, your custom PDFs start from the next Thursday, in sha Allah.

Hamza

---

## 5. Weekly Thursday email (template)

`pipeline/newsletter.py` creates this as a draft automatically. This is roughly what it looks like.

**Subject:** This week's khutbah: <topic>

Assalamu alaikum,

Here are this week's khutbah scripts, ready for Friday.

**Khutbah: <topic> (<surah> <ayat>)**
<one-line summary>
From a khutbah by <speaker>. [Read it on the site](<link>)

*(Supporters version adds: PDF: full version · short version)*

Please read the Arabic once before you deliver it.

JazakumAllahu khayran for your support.
