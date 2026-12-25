/**
 * Let an action run only once at a time. A call while it runs makes it run once more afterwards, so
 * the last run always began after the last call.
 */
export function oneAtATime(action: () => Promise<void>): () => Promise<void> {
  let running: Promise<void> | undefined;
  let isAsked = false;

  async function work(): Promise<void> {
    await Promise.resolve(); // `running` is set first
    try {
      while (isAsked) {
        isAsked = false;
        await action();
      }
    } finally {
      running = undefined;
    }
  }

  return () => {
    isAsked = true;
    return (running ??= work());
  };
}
