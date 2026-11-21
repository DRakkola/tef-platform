export function safeAssetPath(path: string) {
  return (
    path.startsWith("assets/") &&
    !/[\\:%?#]/.test(path) &&
    !Array.from(path).some((char) => char.charCodeAt(0) < 32) &&
    !path.split("/").includes("..")
  );
}
export function safeMediaUrl(value: string) {
  try {
    const url = new URL(value);
    return (
      !url.username &&
      !url.password &&
      (url.protocol === "https:" ||
        (url.protocol === "http:" &&
          ["localhost", "127.0.0.1"].includes(url.hostname)))
    );
  } catch {
    return false;
  }
}
