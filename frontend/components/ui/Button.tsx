import Link from "next/link";

// One solid mint primary per screen, everything else ghost (our UI principles).
// min-h-10 = 40 px tap target, focus ring comes from :focus-visible in globals.css.
type Variant = "primary" | "ghost";
type Size = "md" | "lg";

const BASE =
  "group inline-flex min-h-10 items-center justify-center gap-2 rounded-full text-sm transition duration-300 ease-out-expo disabled:pointer-events-none disabled:opacity-45 aria-disabled:pointer-events-none aria-disabled:opacity-45";
const VARIANTS: Record<Variant, string> = {
  primary: "bg-mint font-semibold text-ink shadow-glow-lg hover:shadow-glow-hover",
  ghost: "border border-line-strong bg-white/[0.04] font-medium text-text hover:bg-white/[0.08]",
};
const SIZES: Record<Size, string> = { md: "px-4 py-2", lg: "px-5 py-3" };

type Look = { variant?: Variant; size?: Size; className?: string };

export function buttonClass({ variant = "primary", size = "md", className = "" }: Look = {}) {
  return `${BASE} ${VARIANTS[variant]} ${SIZES[size]} ${className}`;
}

export function Button({
  variant,
  size,
  className,
  type = "button",
  ...props
}: Look & React.ButtonHTMLAttributes<HTMLButtonElement>) {
  return <button type={type} className={buttonClass({ variant, size, className })} {...props} />;
}

export function ButtonLink({
  variant,
  size,
  className,
  href,
  ...props
}: Look & { href: string } & Omit<React.AnchorHTMLAttributes<HTMLAnchorElement>, "href">) {
  return <Link href={href} className={buttonClass({ variant, size, className })} {...props} />;
}
