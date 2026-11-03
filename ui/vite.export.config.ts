import { defineConfig, Plugin } from 'vite';
import react from '@vitejs/plugin-react';
import { viteSingleFile } from 'vite-plugin-singlefile';
import path from 'node:path';
import fs from 'node:fs';
import { fileURLToPath } from 'node:url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const outDir = path.resolve(__dirname, '../src/agentloupe/export/templates');

const exportTemplatePlugin = (): Plugin => {
  return {
    name: 'agentloupe-export-template-plugin',
    transformIndexHtml(html: string) {
      const placeholderScript =
        '<script id="agentloupe-run-bundle" type="application/json">__AGENTLOUPE_BUNDLE_JSON__</script>';
      if (!html.includes('id="agentloupe-run-bundle"')) {
        return html.replace('</body>', `  ${placeholderScript}\n</body>`);
      }
      return html;
    },
    closeBundle() {
      if (!fs.existsSync(outDir)) {
        fs.mkdirSync(outDir, { recursive: true });
      }
      const sourceHtml = path.join(outDir, 'index.html');
      const targetHtml = path.join(outDir, 'export_template.html');

      if (fs.existsSync(sourceHtml)) {
        fs.copyFileSync(sourceHtml, targetHtml);
        try {
          fs.unlinkSync(sourceHtml);
        } catch {
          // Ignore unlink error if locked
        }
      }
    },
  };
};

export default defineConfig({
  plugins: [react(), viteSingleFile(), exportTemplatePlugin()],
  build: {
    outDir,
    emptyOutDir: false,
    cssCodeSplit: false,
    assetsInlineLimit: 100000000,
    rollupOptions: {
      output: {
        inlineDynamicImports: true,
      },
    },
  },
});
