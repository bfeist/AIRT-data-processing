# Apollo 16 recorder inventory

[Google inventory](https://docs.google.com/spreadsheets/d/1Sf9McqsbcXA-dbF8mWGMEySaxHCZLaSqou1t3gJrBco/edit?gid=0#gid=0) and [window table](recorder_windows.tsv).

NASA SP-4029, Apollo 16 Timeline, [terminal countdown and range zero](https://www.nasa.gov/wp-content/uploads/2023/04/sp-4029.pdf#page=242) and [recovery](https://www.nasa.gov/wp-content/uploads/2023/04/sp-4029.pdf#page=248).
Subtract range zero 1972-04-16T17:54:00Z from UTC to include holds in the T−28 countdown.
The planning interval runs from 1972-04-15T03:54:00Z (GET -38:00:00) to the command module aboard ship at 1972-04-27T21:24:00Z (GET 267:30:00). Times have minute precision.

Assume continuous HR1 and HR2 operation for inventory planning. Divide each unknown span by 1,000 minutes (about the median full reel duration for Apollo 7–15, using 14–18 h labels). Round to the nearest reel and split evenly, rounding boundaries to the nearest minute. The archive on O has no Apollo 16 audio set. All gap IDs are placeholders. Recorder downtime, overlaps and actual handovers remain unknown. Do not use modeled times to place audio.

No A16 reel images or channel-key entries were found on O. Model 18 intervals per recorder through splashdown at GET 265:51:05 and subsequent recovery. Neither recorder has a confirmed reel boundary.
