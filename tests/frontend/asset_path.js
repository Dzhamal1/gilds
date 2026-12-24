/* Test-only lookup of the same logical asset inventory as the HTTP server. */
'use strict';
const fs = require('node:fs');
const path = require('node:path');
const frontendRoot = fs.realpathSync(path.resolve(__dirname, '../../source/frontend'));
const logicalAssets = Object.freeze(JSON.parse(fs.readFileSync(path.join(frontendRoot, 'assets.json'), 'utf8')));

function assetPath(logicalName) {
  if (!Object.hasOwn(logicalAssets, logicalName)) {
    throw new Error('Unlisted frontend asset: ' + logicalName);
  }
  const relative = logicalAssets[logicalName];
  if (typeof relative !== 'string' || path.posix.isAbsolute(relative) ||
      relative.includes('\\') || relative.split('/').includes('..') ||
      path.posix.normalize(relative) !== relative) {
    throw new Error('Invalid frontend asset path: ' + logicalName);
  }
  const filename = path.resolve(frontendRoot, ...relative.split('/'));
  const actual = fs.realpathSync(filename);
  if (!actual.startsWith(frontendRoot + path.sep) || actual !== filename ||
      !fs.statSync(actual).isFile()) {
    throw new Error('Invalid frontend asset file: ' + logicalName);
  }
  return actual;
}

module.exports = {assetPath, frontendRoot, logicalAssets};
