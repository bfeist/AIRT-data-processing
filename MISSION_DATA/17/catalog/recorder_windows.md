# Apollo 17 recorder inventory

[Google inventory](https://docs.google.com/spreadsheets/d/1Sf9McqsbcXA-dbF8mWGMEySaxHCZLaSqou1t3gJrBco/edit?gid=0#gid=0) and [window table](recorder_windows.tsv).

NASA SP-4029, Apollo 17 Timeline, [terminal countdown and range zero](https://www.nasa.gov/wp-content/uploads/2023/04/sp-4029.pdf#page=268) and [recovery](https://www.nasa.gov/wp-content/uploads/2023/04/sp-4029.pdf#page=274).
Subtract range zero 1972-12-07T05:33:00Z from UTC to include holds in the T−28 countdown.
The planning interval runs from 1972-12-05T12:53:00Z (GET -40:40:00) to the command module aboard ship at 1972-12-19T21:28:00Z (GET 303:55:00). Times have minute precision.

Assume continuous HR1 and HR2 operation for inventory planning. Divide each unknown span by 1,000 minutes (about the median full reel duration for Apollo 7–15, using 14–18 h labels). Round to the nearest reel and split evenly, rounding boundaries to the nearest minute. The archive on O has no Apollo 17 audio set. All gap IDs are placeholders. Recorder downtime, overlaps and actual handovers remain unknown. Do not use modeled times to place audio.

O:/30-track-audio/Tape images/A17 contains 20200511_102206.jpg (box), 20200511_102225.jpg (reel), and 20200511_102231.jpg (AS-512 HR1 assignments). HR1U reads 512-114 provisionally because the final digit is overwritten. The 19 December 1972 label runs 16:33–21:14 UTC, GET 299:00–303:41, spanning splashdown at 301:51:59. Model 20 HR1 windows before this reel and 21 HR2 windows. Track the final 14 minutes of HR1 separately without assuming another reel.

[NARA reply, 26 May 2020](https://mail.google.com/mail/u/?authuser=bf%40benfeist.com#all/1725173609b9a675) reports 43 one-inch tapes. Obtain an itemized list before matching that count to individual windows.
