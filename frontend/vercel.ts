const api = process.env.VITE_API_URL?.replace(/\/$/, '');

export const config = {
  framework: 'vite',
  buildCommand: 'npm run build',
  outputDirectory: 'dist',
  routes: [
    ...(api?.startsWith('https://') ? [
      { src: '/api/health', dest: new URL('/health', api).href },
      { src: '/api/(.*)', dest: api + '/$1' },
    ] : [{ src: '/api(?:/.*)?', dest: '/api-unavailable.json', status: 503 }]),
    { handle: 'filesystem' },
    { src: '/.*', dest: '/index.html' },
  ],
};
