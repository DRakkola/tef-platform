import { chromium } from "playwright";

const browser = await chromium.launch({ channel: "chrome", headless: true });
const page = await browser.newPage();
await page.setContent("<h1 id=x>hello</h1>");
console.log("TEXT:", await page.textContent("#x"));
console.log("UA:", (await page.evaluate(() => navigator.userAgent)).slice(0, 70));
await browser.close();
console.log("CHROME_OK");
