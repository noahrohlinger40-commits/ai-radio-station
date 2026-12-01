# AI Radio Station (closed, November 2026)

So, for this project, I wanted to build a 24/7 internet radio station hosted by two AI DJs, Skye and Dex, running for free on my own laptop. I started it on November 18, 2026 and closed it on November 22. It didn't reach its goal, and this is my write-up of what I tried, why it fell short, and what I learned.

## What I set out to build

The plan was two AI hosts with their own personalities talking through real tech news. Skye is curious and upbeat, and Dex is the deadpan skeptic. It started as a music station with DJ breaks, and on day two I turned it into a tech talk show with music in the background. The one rule was that it had to run on my own machine, a laptop with a 4 GB graphics card (RTX 3050) and 32 GB of RAM.

## What I built

The station itself runs. It's one Python file that:

- pulls stories from The Verge, Ars Technica, TechCrunch and BleepingComputer
- has a local 4B model (Qwen3-4B in LM Studio) write the two hosts' conversation about each story
- voices it, mixes it over an instrumental bed and streams it as live MP3 to a page in my browser
- takes listener call-ins from a box on the page, shows live captions, and can cut a captioned clip for social media

## Where it fell short

The part that matters most for radio is how it sounds, and that's where it failed.

**The voices.** When I first listened, my honest reaction was that the voice was horrible, and I couldn't tell the two hosts apart. Part of that was my own bug. A fallback voice played while the real one was still loading, so both hosts came out in the same flat Windows voice. Once I fixed that, the local voice (Kokoro) was clearer but still sounded like text-to-speech. Google's Gemini voices sounded way better, but they run in the cloud, and the free tier only covered about 10 stories a day.

**The writing.** The back and forth between the hosts felt off. I compared our scripts against 32 episodes of real two-host shows and found that real hosts talk in uneven turns. About a third of their turns are five words or less, while ours were 12 to 37 words every single turn. Rewriting the prompt helped a lot. Short reactions went from 0% to 15% of turns, and banned filler phrases dropped from 32.7 to 1.1 per 1,000 words. The 4B model still looped on the same lines, made up numbers that weren't in the story, and even invented things about me.

**The training.** The real fix for both problems was fine-tuning, and that's where my laptop hit its limit. An earlier test of fine-tuning the 4B model took 2,776 seconds just to reach step 5 and ran past the 4 GB of graphics memory. A smaller 1.7B model was still possible on paper, but it needed a bigger local model to write the training examples first, which needed about 12 GB of free RAM, and I never got that run going. For the voices, I looked at the open models that sound like a real conversation, with laughs, breaths and people talking over each other. Dia, the main one built for two-person dialogue, lists about 4.4 GB of graphics memory just to run, which is already more than my card has, and the others I checked were bigger or didn't say. So a fully local station that sounds natural just isn't something this laptop can do.

## What I learned

Check the hardware before picking the goal. I decided on "fully local and natural sounding" before I checked what a 4 GB card could actually run or train. A quick check on day one would have told me most of this.

Licensing is part of the project, not an afterthought. I didn't realize that playing popular songs on a public stream needs yearly music licenses, or that a real FM frequency needs a license only nonprofits can get. So I used free Creative Commons indie songs instead and credited every artist on the station's page.

Listen to the real thing early. My automated checks all passed, and it was my first listen that caught the fallback voice hiding the real one.

Measure against real people instead of guessing. "It sounds off" didn't help me fix anything. Comparing against 32 real episodes gave me numbers I could actually work on.

Prompting a small model has a ceiling. Every prompt change made the scripts a little better, but none of them stopped the 4B from making things up. At some point more tweaking is just more time.

Give the AI less room where facts matter. The hosts only got the headline and summary of each story, and the news facts held up when I checked them. The one spot where I let it riff, a running joke about me, is where it invented things, so I cut the joke.

Know when to call it. After five days, the honest answer was that my laptop can't do what I wanted, and more tweaks wouldn't change that.

## Where it stands

The code still runs and the research notes are saved, so if I get better hardware or decide a cloud budget is okay, I can pick it back up. For now, I'm calling it a failed project and moving on with what I learned.
