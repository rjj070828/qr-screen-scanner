// 打包前自动递增版本号：默认补丁号（patch +1），可用 --major / --minor 指定层级
// 用法：node bump.js [--major|--minor|--patch]
const fs = require('fs');
const path = require('path');

const pkgPath = path.join(__dirname, 'package.json');
const pkg = JSON.parse(fs.readFileSync(pkgPath, 'utf8'));

const arg = process.argv.find(a => ['--major', '--minor', '--patch'].includes(a));
const level = arg ? arg.replace('--', '') : 'patch';

let [major = 0, minor = 0, patch = 0] = String(pkg.version || '1.0.0')
  .split('-')[0]
  .split('.')
  .map(n => parseInt(n, 10) || 0);

if (level === 'major') { major += 1; minor = 0; patch = 0; }
else if (level === 'minor') { minor += 1; patch = 0; }
else { patch += 1; }

const next = `${major}.${minor}.${patch}`;
const old = pkg.version || '1.0.0';
pkg.version = next;

fs.writeFileSync(pkgPath, JSON.stringify(pkg, null, 2) + '\n', 'utf8');
console.log(`版本号已递增：${old} -> ${next}`);
