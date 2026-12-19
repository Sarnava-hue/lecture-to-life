// Start the isolated classroom demo without inheriting application or Compose settings.
const { spawnSync } = require("node:child_process");
const { existsSync } = require("node:fs");
const path = require("node:path");
const root = path.join(__dirname, "..");
const frontend = path.join(root, "frontend");
const next = path.join(frontend, "node_modules", "next", "dist", "bin", "next");
const action = process.argv[2] || "check";
const env = Object.fromEntries(Object.entries(process.env).filter(([key]) =>
  !/^(COMPOSE_|LTL_|POSTGRES_|CELERY_|GEMINI_|SMTP_|DATABASE_URL$|SECRET_KEY$|ENVIRONMENT$|CORS_ORIGINS$|FRONTEND_URL$|ACCESS_TOKEN_EXPIRE_MINUTES$|MAX_UPLOAD_SIZE_MB$|NEXT_PUBLIC_)/i.test(key)
));
const project = ["compose", "-f", "docker-compose.yml", "--env-file", "examples/water-cycle/demo.env", "-p", "ltl-demo"];
function docker(args, capture = false) {
  const result = spawnSync("docker", args, {
    cwd: root, env, encoding: "utf8", stdio: capture ? ["ignore", "pipe", "inherit"] : "inherit",
  });
  if (result.error?.code === "ENOENT") {
    throw new Error("Docker is missing. Follow steps 1–3 in docs/windows-docker.md, then reopen PowerShell.");
  }
  if (result.error || result.status !== 0) {
    throw new Error("Docker command failed. Check that Docker Desktop is running and read the error above.");
  }
  return result.stdout?.trim();
}
function run() {
  if (!["check", "start", "stop", "status"].includes(action)) {
    throw new Error("Use node scripts/demo.cjs check, start, status or stop.");
  }
  const host = (env.DOCKER_CONTEXT ? "" : env.DOCKER_HOST) ||
    docker(["context", "inspect", "--format", "{{.Endpoints.docker.Host}}"], true);
  if (!/^(unix|npipe):\/\//.test(host)) throw new Error("Switch Docker to a local Linux engine before running the demo.");
  if (docker(["info", "--format", "{{.OSType}}"], true) !== "linux") {
    throw new Error("Switch Docker Desktop to Linux containers and retry.");
  }
  docker([...project, "config", "--quiet"]);
  if (action === "stop") return docker([...project, "stop"]);
  if (action === "status") return docker([...project, "ps"]);
  if (action === "check") {
    console.log("Docker's Linux engine and demo configuration are ready.");
    console.log(existsSync(next) ? "Run node scripts/demo.cjs start" : "Run npm.cmd --prefix frontend ci first.");
    return;
  }
  if (!existsSync(next)) throw new Error("Install frontend packages with npm.cmd --prefix frontend ci and retry.");
  // On Windows the Ollama CLI also starts the installed desktop service.
  const reader = spawnSync("ollama", ["list"], {
    windowsHide: true, encoding: "utf8", timeout: 15000,
    env: { ...env, OLLAMA_HOST: "127.0.0.1:11434" },
  });
  if (reader.status === 0 && /^qwen3-vl:4b-instruct\s/m.test(reader.stdout)) {
    console.log("Local PDF handwriting reader detected.");
  } else {
    console.log("For handwritten PDFs, start Ollama and run ollama pull qwen3-vl:4b-instruct. Printed text still works without it.");
  }
  docker([...project, "up", "-d", "--build", "--wait", "--wait-timeout", "240"]);
  docker([...project, "ps"]);
  console.log("Once the website is ready, open http://localhost:3000/register with a fictional account.");
  console.log("Stop the website with Ctrl+C and then run node scripts/demo.cjs stop to pause containers.");
  const site = spawnSync(process.execPath, [next, "dev", "--hostname", "localhost", "--port", "3000"], {
    cwd: frontend, stdio: "inherit",
    env: { ...env, NEXT_PUBLIC_API_URL: "http://localhost:18000", NEXT_PUBLIC_USE_MOCK_DATA: "false" },
  });
  if (site.error) throw site.error;
  process.exitCode = site.status ?? 1;
}
try {
  run();
} catch (error) {
  console.error(error.message);
  process.exitCode = 1;
}
