import Link from "next/link";

const paths: Record<string, string> = {
  Home: "M3 11l9-8 9 8M5 10v10h14V10",
  "Support chat": "M4 5h16v11H9l-5 4z",
  Admin: "M12 3l8 3v6c0 5-8 9-8 9s-8-4-8-9V6z",
  Approvals: "M4 12l5 5L20 6",
  Tickets: "M4 6h16M4 12h16M4 18h10",
  "Log out": "M10 4H4v16h6M9 12h12m-5-5 5 5-5 5",
};
export function Icon({ name }: { name: string }) {
  return (
    <svg
      aria-hidden="true"
      width="21"
      height="21"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.8"
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      <path d={paths[name]} />
    </svg>
  );
}
export function HomeLink({ label = "Home" }: { label?: string }) {
  return (
    <Link className="home-link" href="/">
      <Icon name="Home" />
      {label}
    </Link>
  );
}
