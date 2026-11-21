export class EmailConfirmationRequiredError extends Error {
  readonly email: string;

  constructor(email: string) {
    super("Confirmez votre adresse courriel pour continuer.");
    this.name = "EmailConfirmationRequiredError";
    this.email = email;
  }
}
