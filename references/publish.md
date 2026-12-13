# The publish kit

`publish.py` assembles and checks. The words are yours to write, per video, into `meta.json`. This file is how to
write them so the video is found: by search, and by AI assistants that answer questions by quoting pages.

## Title

- Lead with the words people type, then a colon, then what the viewer gets.
  "Invoice reminders that get paid: set up Northwind in ten minutes".
- Under about 70 characters shows in full in search. 100 is the hard limit.
- In a series, a prefix like "Lesson 4:" helps people follow the order; put it first.
- No clickbait the video does not deliver. No all capitals.

## Description

The first line is what shows in search results and what an assistant is most likely to quote. Make it one sentence
that says what the viewer will learn and names the product once. Then:

- **body**: two or three sentences on what happens in the video, in order.
- **chapters**: see below.
- **learn**: three to five things the viewer can do afterwards, each starting with a verb.
- **questions**: two to four real questions, phrased the way someone would type or ask them, each with a one or two
  sentence answer that stands on its own. Name the product in the answer ("In Northwind you..."), because an
  assistant may quote the answer without the rest of the page. Only answers the video actually gives.
- **links**: where to go next. Links to the channel's own site get the tracking tag from the settings file.

The settings file adds the standing "about" block, standing links and default hashtags to every video.

## Chapters

Take them from the transcript, at the moment each new idea starts. Name each by what the viewer sees or learns
there, in search words, not "Intro" and "Part 2". YouTube's rules, which the tool checks: the first chapter is at
0:00, there are at least three, each is at least 10 seconds long, in rising order.

## Tags and hashtags

Tags matter little; give five to ten phrases, the product name and common misspellings. Hashtags: three, the first
three show above the title. More than fifteen and YouTube ignores them all.

## Thumbnail

`"thumbnail": {"at": 12.0, "text": "Get paid on time"}`. Pick a moment where the face is open and the eyes are
visible. Four or five words; the tool puts them on the side the face is not on and shrinks long text, which is a
sign to cut it. The file is 1280 × 720 and under 2 MB.

## Captions

Made from the same word timings as the graphics: at most two lines of 42 characters, broken at sentence ends and
pauses. Read the file once before uploading. Speech recognition gets names, product words and numbers wrong, and a
wrong name in captions is also a wrong name in search.

## Word rules

`words.never` in the settings file lists words the brand does not use; `words.always` maps a wrong spelling to the
right one. The kit refuses to build with a violation in the title, description, tags or thumbnail. Web addresses are
left alone.

## What stays with a person

Uploading the file, pressing Publish, and one read of the description by someone other than the writer. Facts,
prices and claims in the text are the publisher's to verify; the kit checks form, not truth.
