export default function HexIcon({ size = 14, className = "" }) {
  return (
    <div
      className={`inline-block ${className}`}
      style={{
        width: size,
        height: size,
        background: "#00ff66",
        clipPath:
          "polygon(25% 0%, 75% 0%, 100% 50%, 75% 100%, 25% 100%, 0% 50%)",
      }}
    />
  );
}

