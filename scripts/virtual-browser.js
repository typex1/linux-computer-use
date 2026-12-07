#!/usr/bin/env node
"use strict";

const [modulePath, profilePath, url = "about:blank"] = process.argv.slice(2);
if (!modulePath || !profilePath) {
  console.error("usage: virtual-browser.js PLAYWRIGHT_MODULE PROFILE [URL]");
  process.exit(2);
}

const { chromium } = require(modulePath);
let context;
let stopping = false;

async function stop(signal) {
  if (stopping) return;
  stopping = true;
  try {
    if (context) await context.close();
  } finally {
    process.exit(signal ? 0 : 1);
  }
}

process.on("SIGTERM", () => stop("SIGTERM"));
process.on("SIGINT", () => stop("SIGINT"));
process.on("uncaughtException", error => {
  console.error(error);
  stop();
});
process.on("unhandledRejection", error => {
  console.error(error);
  stop();
});

(async () => {
  context = await chromium.launchPersistentContext(profilePath, {
    headless: false,
    viewport: null,
    args: [
      "--no-sandbox",
      "--disable-dev-shm-usage",
      "--force-renderer-accessibility",
      "--window-position=0,0",
      "--window-size=1400,860",
    ],
  });
  const pages = context.pages();
  const page = pages[0] || await context.newPage();
  if (url !== "about:blank") await page.goto(url, { waitUntil: "domcontentloaded" });
  console.log(`Chromium ready: ${await page.title()} (${page.url()})`);
  // Keep the controller alive; Playwright closes Chromium when this exits.
  setInterval(() => {}, 60_000);
})();
