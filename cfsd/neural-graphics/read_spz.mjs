// Read a tiny fixture with Niantic's externally supplied WASM build on the CPU.
import { readFile } from 'node:fs/promises';
import { resolve } from 'node:path';
import { pathToFileURL } from 'node:url';

const [modulePath, scenePath] = process.argv.slice(2);
const { default: initialize } = await import(pathToFileURL(resolve(modulePath)));
const spz = await initialize();
const cloud = spz.loadSpzFromBuffer(await readFile(scenePath), { to: spz.CoordinateSystem.RUB });
const fields = ['positions', 'colors', 'scales', 'rotations', 'alphas', 'sh'];
console.log(JSON.stringify(Object.fromEntries(fields.map(name => [name, Array.from(cloud[name])]))));
