import fs from "node:fs";
import { execFileSync } from "node:child_process";
function cap(...args) {
  execFileSync(
    process.execPath,
    ["node_modules/@capacitor/cli/bin/capacitor", ...args],
    { stdio: "inherit" },
  );
}
if (!fs.existsSync("android")) cap("add", "android");
const base = "android/app/src/main/";
for (const name of fs.readdirSync("native").filter((f) => f.endsWith(".java")))
  fs.copyFileSync("native/" + name, base + "java/in/asr/atlas/" + name);
let file = base + "AndroidManifest.xml";
let xml = fs
  .readFileSync(file, "utf8")
  .replace('android:allowBackup="true"', 'android:allowBackup="false"');
if (!xml.includes(".LensActivity"))
  xml = xml
    .replace(
      "<application",
      [
        ...["CAMERA", "ACCESS_FINE_LOCATION", "ACCESS_COARSE_LOCATION"].map(
          (p) =>
            '<uses-permission android:name="android.permission.' + p + '" />',
        ),
        '<application android:usesCleartextTraffic="false"',
      ].join("\n"),
    )
    .replace(
      "</application>",
      '<activity android:name=".LensActivity" android:exported="false" android:screenOrientation="portrait" /></application>',
    );
fs.writeFileSync(file, xml);
file = "android/app/build.gradle";
let gradle = fs.readFileSync(file, "utf8");
if (!gradle.includes("camera-camera2"))
  fs.appendFileSync(
    file,
    "\ndependencies {\n" +
      ["camera-camera2", "camera-lifecycle", "camera-view"]
        .map((n) => '    implementation "androidx.camera:' + n + ':1.4.2"')
        .join("\n") +
      "\n}\n",
  );
cap("sync", "android");
