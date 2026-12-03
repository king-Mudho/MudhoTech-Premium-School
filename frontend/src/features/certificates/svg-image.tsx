/**
 * Shows server-rendered document artwork.
 *
 * Always through `<img>`: an SVG loaded as an image cannot run scripts or
 * fetch anything, so even artwork that was tampered with stays inert. Never
 * inline it with `dangerouslySetInnerHTML`.
 */

/* eslint-disable @next/next/no-img-element -- data: URIs; next/image adds nothing here */

export function svgDataUri(svg: string) {
  return `data:image/svg+xml;charset=utf-8,${encodeURIComponent(svg)}`;
}

export function SvgImage({
  svg,
  alt,
  className,
  style,
}: {
  svg: string;
  alt: string;
  className?: string;
  style?: React.CSSProperties;
}) {
  return <img src={svgDataUri(svg)} alt={alt} className={className} style={style} draggable={false} />;
}

/** Resolves once every image in the print region has decoded. */
export async function printWhenImagesReady() {
  const images = Array.from(document.querySelectorAll<HTMLImageElement>(".print-region img"));
  await Promise.all(images.map((image) => image.decode().catch(() => undefined)));
  window.print();
}
