# Phone apps and browser extension

All three exist so that nobody has to copy an NYT cookie.

| Folder | What it is |
| --- | --- |
| `android/`, `ios/` | Small native shells around the website's own files |
| `shared/` | `app.js` answers the page's `/api/crossplay/` calls on the phone; `game-data.js` is the replay code from `crossplay_server.py` |
| `../extension/` | The Chrome and Edge extension that connects the website on a computer |

## How the apps work

- `build_web.py` copies the website into the app, Quackle included, so nothing is downloaded at start and saved games open offline. **A change to the website reaches the apps only in a new build.**
- **Sign in to NYT** opens NYT's own page inside the app. The session stays in the app's cookie store; native code adds it to requests, and no script can read it. When it expires, NYT's page opens again.
- The apps stay upright when the phone is turned. An iPad still turns.
- Without a website account, games and analysis are stored on the phone only, and older games stay after NYT stops listing them.
- **Sync with website** signs in with Google and shares games and analysis with the website. The app also gives the website the NYT session, which it stores encrypted like a remembered cookie. This needs `app-sign-in.html` on the website.

### Finished games while the Android app is closed

- `Check.java` runs about every 15 minutes, when Android allows it. It asks NYT for the recent games with one request, through the phone's own NYT session. If that session is missing or NYT no longer knows it, the page asks at every second check, through the website account if there is one. It runs on an alarm, because Android limits the time an app's jobs may take and an analysis uses that up. A regular job is the second way to start it.
- `Background.java` starts the page (without a screen if the app is closed) only when a game has finished or an analysis was cut short.
- A run that could not load the list, or whose analysis failed, comes back by itself up to six times. The ⋯ menu shows when the last check ran and how it ended, what the last eight found (**Recent checks**), and a button that sends a test notification.
- Android stops the work after about 10 minutes. Every analyzed move is saved, so the next run goes on from there. Leaving the app during an analysis also starts a run.
- `Notices.java` shows one notification for each new game, which opens it: "Game finished" as soon as a check finds the game (`Check.java`, or the page through `app.listed`), and "Analysis ready" in its place. Both make a sound, and Android's settings can silence each kind. Turning notifications off in the ⋯ menu also turns off the checks.
- The app also asks NYT whenever it is opened, and every 15 minutes while it is open (`refreshGamesIfDue` in `index.html`). Games it finds then are announced too. Opening a game removes its notification.
- `checkForGames` in `shared/app.js` is the page's side. The iPhone app has none of this: iOS gives a closed app too little time to analyze a game.

## The website's address

It is in two places, and a test keeps them equal: `webOrigin` in `config.json`, and `matches` in `../extension/manifest.json`. After a change, publish new versions of the apps and the extension. Never use a wildcard such as `*.vercel.app` in `matches`: any site it covers could ask for the NYT session.

## Build

The **Phone apps** workflow builds both apps, checks them on a virtual Android phone and iPhone, and keeps the files under the run's Artifacts. It runs when `apps/` changes, or from **Run workflow**. The iPhone part is paused: it only runs from **Run workflow** with the iPhone box ticked.

On your own computer:

```bash
cd apps/android && gradle assembleDebug          # JDK 17, Android SDK 35, Gradle 8.11
cd apps/ios && xcodegen && open Crosscheck.xcodeproj   # Mac with Xcode; brew install xcodegen
```

Set `CROSSCHECK_BUILD` to a number higher than the last build you gave out. The app shows it on the About page (⋯ menu), and Android shows it as version 1.0.*number* in App info.

### Android signing

Android installs an update only when it has the same signing key as the installed app. Keep the key safe and out of this repository. For signed builds in GitHub, add the repository secrets `CROSSCHECK_KEYSTORE_BASE64` and `CROSSCHECK_KEYSTORE_PASSWORD` (key alias `crosscheck`). Without them the workflow's APK is unsigned.

### iPhone signing

The workflow's `.ipa` is unsigned, and iPhones refuse it until it is signed. Open the project in Xcode and choose your team, or sign the file with a tool such as Sideloadly. A free Apple ID works for seven days at a time; TestFlight and the App Store need the paid Apple Developer Program.

## Try the extension

In Chrome or Edge, open `chrome://extensions`, turn on **Developer mode**, choose **Load unpacked**, and pick the `extension` folder. Then open the website: it connects by itself when that browser is signed in to NYT, and otherwise shows **Connect NYT**.

## Tests

`check_background.py` finishes synthetic games on a virtual Android phone while the app is closed, and expects both notifications for each. `test_phone_app.py` runs the app's web layer with synthetic NYT data and checks `game-data.js` against the server's replay code. `test_nyt_extension.py` covers the extension. Both are part of `npm test`.
