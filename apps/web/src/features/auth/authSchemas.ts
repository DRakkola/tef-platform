import { z } from "zod";
import type { AuthMode } from "./authNavigation";

export const userProfileSchema = z.object({
  id: z.string().min(1),
  email: z.email(),
  role: z.enum(["student", "teacher", "admin"]),
  first_name: z.string().nullish(),
  last_name: z.string().nullish(),
  is_active: z.boolean().optional(),
  is_verified: z.boolean().optional(),
  target_exam: z.string().nullish(),
  target_level: z.string().nullish(),
});

export const authResponseSchema = z.object({
  access_token: z.string().min(1),
  user: userProfileSchema,
});

export function authFormSchema(mode: AuthMode) {
  return z.object({
    email: z
      .string()
      .trim()
      .pipe(z.email("Saisissez une adresse courriel valide.")),
    password: z
      .string()
      .min(
        mode === "register" ? 12 : 1,
        mode === "register"
          ? "Utilisez au moins 12 caractères."
          : "Saisissez votre mot de passe.",
      )
      .max(128, "Utilisez au maximum 128 caractères."),
    targetLevel: z.enum(["B1", "B2", "C1"]),
    invitationCode:
      mode === "register"
        ? z.string().trim().max(128, "Ce code est trop long.")
        : z.string(),
  });
}
export type AuthFormValues = z.infer<ReturnType<typeof authFormSchema>>;

export const verificationResponseSchema = z.object({
  status: z.literal("verification_required"),
  email: z.email(),
});
