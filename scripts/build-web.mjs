// Copie les fichiers de l'app web (à la racine du repo) dans www/,
// le dossier que Capacitor embarque dans l'app iOS.
import { cpSync, mkdirSync, rmSync } from "node:fs";

const files = ["index.html", "router.js", "road.js", "data.json", "road.json", "adresses.json", "manifest.webmanifest", "icons"];
rmSync("www", { recursive: true, force: true });
mkdirSync("www");
for (const f of files) cpSync(f, `www/${f}`, { recursive: true });
console.log(`www/ prêt (${files.length} fichiers)`);
