export default {
  server: {
    host: "127.0.0.1",
    proxy: { "/api": "http://127.0.0.1:8000" },
    fs: {
      deny: [".env*", "**/private/**", "**/*.db", "**/*.sqlite*", "**/*.key"],
    },
  },
};
