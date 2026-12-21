export function AgroBotLogo({ size = 28 }: { size?: number }) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 48 48"
      fill="none"
      aria-hidden="true"
    >
      {/* Rover base */}
      <path
        d="M10 33h28a3 3 0 0 1 3 3v1.5a2.5 2.5 0 0 1-2.5 2.5h-29A2.5 2.5 0 0 1 7 37.5V36a3 3 0 0 1 3-3Z"
        fill="currentColor"
        fillOpacity="0.22"
        stroke="currentColor"
        strokeWidth="2"
      />
      <circle cx="14" cy="40" r="3.2" fill="currentColor" />
      <circle cx="34" cy="40" r="3.2" fill="currentColor" />
      {/* Maize stem & dual leaves */}
      <path
        d="M24 33V17"
        stroke="currentColor"
        strokeWidth="2.4"
        strokeLinecap="round"
      />
      <path
        d="M24 25.5c-6.5 0-11.5-4-11.5-9.8 5.8 0 10.6 3.2 11.5 9.8Z"
        fill="currentColor"
      />
      <path
        d="M24 21.5c6.5 0 11.5-4 11.5-9.8-5.8 0-10.6 3.2-11.5 9.8Z"
        fill="currentColor"
        fillOpacity="0.78"
      />
      {/* AI vision / neural node */}
      <circle cx="24" cy="10" r="3" fill="currentColor" />
      <path
        d="M17 11.5 21.2 10M31 11.5 26.8 10"
        stroke="currentColor"
        strokeWidth="1.8"
        strokeLinecap="round"
      />
    </svg>
  );
}
