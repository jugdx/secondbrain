/** Error returned by the API, with the body of the response (e.g. `can_force` when a secret is detected). */
export class ApiError extends Error {
  readonly status: number;
  readonly data: Record<string, unknown>;

  constructor(status: number, message: string, data: Record<string, unknown> = {}) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.data = data;
  }

  get canForce(): boolean {
    return this.data["can_force"] === true;
  }
}

export const isApiError = (e: unknown): e is ApiError => e instanceof ApiError;
