import {defineConfig} from 'vite';
import react from '@vitejs/plugin-react';
import tailwind from '@tailwindcss/vite';
export default defineConfig(({command})=>({plugins:[react(),tailwind()],server:{port:5173,proxy:{'/api':'http://127.0.0.1:8000','/health':'http://127.0.0.1:8000','/ready':'http://127.0.0.1:8000','/docs':'http://127.0.0.1:8000','/openapi.json':'http://127.0.0.1:8000'}},build:{outDir:'../app/static/v2',emptyOutDir:true,assetsDir:'assets'},base:command==='build'?'/static/v2/':'/'}));
