const fs = require('fs');
const path = require('path');
const esbuild = require('esbuild');

const args = process.argv.slice(2);
const isWatch = args.includes('--watch');
const isProduction = args.includes('--production');

const rootDir = __dirname;

/**
 * Resolver plugin using Node filesystem APIs.
 * Ensures robust resolution across Windows NTFS junctions/symlinks
 * and handles external 'vscode' module gracefully.
 */
function createNodeFsPlugin(baseDir) {
  return {
    name: 'node-fs-resolver',
    setup(build) {
      build.onResolve({ filter: /^vscode$/ }, () => {
        return { path: 'vscode', external: true };
      });

      build.onResolve({ filter: /.*/ }, (args) => {
        if (args.path === 'vscode') {
          return { path: 'vscode', external: true };
        }

        let resolvedPath;
        if (path.isAbsolute(args.path)) {
          resolvedPath = args.path;
        } else if (args.importer) {
          resolvedPath = path.resolve(path.dirname(args.importer), args.path);
        } else {
          resolvedPath = path.resolve(baseDir, args.path);
        }

        const extensions = ['', '.ts', '.tsx', '.js', '.jsx', '.json'];
        for (const ext of extensions) {
          const candidate = resolvedPath + ext;
          if (fs.existsSync(candidate) && fs.statSync(candidate).isFile()) {
            return { path: candidate, namespace: 'node-fs' };
          }
          const indexCandidate = path.join(resolvedPath, 'index' + ext);
          if (fs.existsSync(indexCandidate) && fs.statSync(indexCandidate).isFile()) {
            return { path: indexCandidate, namespace: 'node-fs' };
          }
        }

        return null;
      });

      build.onLoad({ filter: /.*/, namespace: 'node-fs' }, async (args) => {
        const contents = await fs.promises.readFile(args.path, 'utf8');
        const ext = path.extname(args.path);
        let loader = 'default';
        if (ext === '.ts') loader = 'ts';
        else if (ext === '.tsx') loader = 'tsx';
        else if (ext === '.js') loader = 'js';
        else if (ext === '.jsx') loader = 'jsx';
        else if (ext === '.json') loader = 'json';
        return { contents, loader, resolveDir: path.dirname(args.path) };
      });
    },
  };
}

/** @type {import('esbuild').BuildOptions} */
const buildOptions = {
  entryPoints: ['src/extension.ts'],
  bundle: true,
  outfile: path.join(rootDir, 'dist', 'extension.js'),
  external: ['vscode'],
  format: 'cjs',
  platform: 'node',
  target: 'node20',
  sourcemap: !isProduction,
  minify: isProduction,
  logLevel: 'info',
  plugins: [createNodeFsPlugin(rootDir)],
};

async function main() {
  if (isWatch) {
    const ctx = await esbuild.context(buildOptions);
    await ctx.watch();
    console.log('[esbuild] Watching for changes...');
  } else {
    await esbuild.build(buildOptions);
    console.log('[esbuild] Build complete.');
  }
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
