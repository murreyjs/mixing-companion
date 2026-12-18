// LiveApi and Scheduler over Max's LiveAPI and Task (F7 plan Phase 4). Not run under Node.
//
// One shared LiveAPI object is re-pointed by path, which Phase 3 measured at about 0.24 ms
// against about 1 ms by id. It's only re-pointed when the path changes, so a parameter's six
// reads cost one re-point.
import type { LiveApi, LiveValue, Observer, Scheduler } from "./live";

function toList(result: unknown): LiveValue[] {
  if (result === undefined || result === null) return [];
  const items: unknown[] = Array.isArray(result) ? result : [result];
  const list: LiveValue[] = [];
  for (const item of items) list.push(typeof item === "number" ? item : String(item));
  return list;
}

export class MaxLiveApi implements LiveApi {
  private api: LiveAPI | undefined;
  private current = "";

  /** LiveAPI can't be made before live.thisdevice's bang, so the object is made on first use. */
  private at(path: string): LiveAPI {
    if (this.api === undefined) {
      this.api = new LiveAPI(undefined, path);
      this.current = path;
    } else if (this.current !== path) {
      this.api.path = path;
      this.current = path;
    }
    return this.api;
  }

  get(path: string, property: string): LiveValue[] {
    return toList(this.at(path).get(property));
  }

  set(path: string, property: string, value: LiveValue): void {
    this.at(path).set(property, value);
  }

  call(path: string, fn: string, ...args: LiveValue[]): LiveValue[] {
    return toList(this.at(path).call(fn, ...args));
  }

  id(path: string): number {
    return Number(this.at(path).id);
  }

  getChildren(path: string, property: string): string[] {
    const count = this.at(path).getcount(property);
    const paths: string[] = [];
    for (let i = 0; i < count; i++) paths.push(path + " " + property + " " + String(i));
    return paths;
  }

  /**
   * One LiveAPI per observer, so its callback and str_for_value need no re-pointing (Decision
   * 7). Setting property calls back at once with ["id", n] and then the value
   * (phase-3-results.md, check 2): the id is dropped and the value passed on as registering.
   */
  observe(path: string, property: string, callback: (values: LiveValue[], registering: boolean) => void): Observer {
    let registering = true;
    const api = new LiveAPI((args: unknown) => {
      const list = toList(args);
      if (list[0] !== property) return;
      callback(list.slice(1), registering);
    }, path);
    api.property = property;
    registering = false;
    return {
      call: (fn: string, ...args: LiveValue[]) => toList(api.call(fn, ...args)),
      release: () => {
        api.property = "";
      },
    };
  }
}

export class MaxScheduler implements Scheduler {
  now(): number {
    return Date.now();
  }

  later(fn: () => void, delayMs?: number): void {
    new Task(fn).schedule(delayMs ?? 0);
  }
}

/** "8.5.8" from max.version's digits (858). Anything else is passed on as it is. */
export function maxVersion(): string {
  const digits = String(max.version);
  return /^\d{3}$/.test(digits) ? digits.split("").join(".") : digits;
}
