/** Lets the browser draw, take input and answer between two parts of a long task. */
export const pause = () => globalThis.scheduler?.yield?.() ?? new Promise((done) => setTimeout(done, 0));
