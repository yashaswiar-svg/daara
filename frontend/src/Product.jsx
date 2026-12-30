import React from "react";
import {
  ArrowLeft,
  ArrowRight,
  Check,
  MoveUpRight,
  Upload,
} from "lucide-react";

function StoreLink({ product }) {
  if (!product.url?.startsWith("https://")) return null;
  return (
    <a
      className="shop-link"
      href={product.url}
      target="_blank"
      rel="noopener noreferrer"
      referrerPolicy="no-referrer"
    >
      {product.kind === "image"
        ? "Open source image"
        : "View original product · " + product.store}
      <MoveUpRight />
    </a>
  );
}

function money(value, currency) {
  if (value === undefined || value === null) return "";
  const text = String(value);
  return currency === "INR" && /^[0-9.,]+$/.test(text) ? "₹" + text : [currency, text].filter(Boolean).join(" ");
}

function Information({ product: p, details = {} }) {
  const price = money(p.price, p.currency);
  const mrp = money(details.mrp, p.currency);
  const facts = [
    p.brand,
    details.colours?.length ? details.colours.join(", ") : p.colour,
    p.fabric,
    p.sku && "SKU " + p.sku,
  ].filter(Boolean);
  const extra = [
    details.rating !== undefined && "★ " + details.rating + (details.review_count !== undefined ? " (" + details.review_count + ")" : ""),
    details.availability,
    details.saree_length_m && "Length ≈ " + details.saree_length_m + " m",
    details.saree_width_m && "Width ≈ " + details.saree_width_m + " m",
    details.blouse,
    details.pattern,
    details.weave,
    details.occasion,
    details.care,
  ].filter(Boolean);
  return (
    <>
      {facts.length > 0 && <p className="facts">{facts.join(" · ")}</p>}
      {price && (
        <p className="price">
          {price}
          {mrp && mrp !== price && <del>{mrp}</del>}
          {details.discount_percent > 0 && (
            <b className="discount">{details.discount_percent}% off</b>
          )}{" "}
          <span>Check the store for today’s price.</span>
        </p>
      )}
      {extra.length > 0 && (
        <ul className="product-meta">
          {extra.map((item, i) => (
            <li key={i}>{item}</li>
          ))}
        </ul>
      )}
      {(details.mrp !== undefined || details.rating !== undefined || extra.length > 0) && (
        <small className="source-note">
          {details.metadata_source || "Store metadata"} · Not independently verified.
        </small>
      )}
    </>
  );
}

const DETAIL_KEYS = [
  "mrp",
  "discount_percent",
  "rating",
  "review_count",
  "availability",
  "colours",
  "saree_length_m",
  "saree_width_m",
  "blouse",
  "pattern",
  "weave",
  "occasion",
  "care",
  "metadata_source",
];

export function ProductCard({ product }) {
  const details = Object.fromEntries(
    DETAIL_KEYS.filter((k) => product[k] !== undefined).map((k) => [k, product[k]]),
  );
  return (
    <section className="origin" aria-label="Product source">
      <div>
        <b>{product.host}</b>
        <small>
          {" "}
          ·{" "}
          {product.source === "upload"
            ? "Photo uploaded by you"
            : "Photo " + product.photo_number + " from link"}
        </small>
        <Information product={product} details={details} />
        {product.description && (
          <details>
            <summary>Store description</summary>
            <p>{product.description}</p>
          </details>
        )}
      </div>
      <StoreLink product={product} />
    </section>
  );
}

export function LinkPreview({
  data,
  choice,
  onChoose,
  back,
  attach,
  analyse,
  children,
}) {
  const { product, photos, notice, details = {} } = data;
  const photo = photos[choice];
  return (
    <main className={"review-link" + (photo ? "" : " no-photo")}>
      <div className="listing">
        <button className="back" onClick={back}>
          <ArrowLeft /> Change link
        </button>
        <p className="kicker">
          <span />
          {product.host}
        </p>
        <h1>
          {product.title ||
            (photo ? "Check your saree photo" : "Add a product photo")}
        </h1>
        <Information product={product} details={details} />
        <StoreLink product={product} />
      </div>
      {photo && (
        <figure>
          <img alt={"Product photo " + (choice + 1)} src={photo.thumb} />
          <figcaption aria-live="polite">
            Photo {choice + 1} of {photos.length} · {photo.width} ×{" "}
            {photo.height} px
          </figcaption>
        </figure>
      )}
      <div className="selection">
        {photo ? (
          <>
            <b>
              {photos.length > 1
                ? "Choose the clearest view"
                : "Check the design and colour"}
            </b>
            <p>
              Make sure the photo shows your saree and its details. We’ll
              analyse the full image behind this preview.
            </p>
            {photos.length > 1 && (
              <div
                className="photo-row"
                role="group"
                aria-label="Product photos"
              >
                {photos.map((item, i) => (
                  <button
                    key={i}
                    aria-pressed={choice === i}
                    aria-label={"Select photo " + (i + 1)}
                    onClick={() => onChoose(i)}
                  >
                    <img src={item.thumb} alt="" />
                    {choice === i && <Check />}
                  </button>
                ))}
              </div>
            )}
          </>
        ) : (
          <>
            <p className="notice" role="status">
              {notice}
            </p>
            <p>
              Choose a JPG, PNG or WebP photo you can use, up to 16 MB. We’ll
              save it with this link.
            </p>
          </>
        )}
        {children}
        <div className="link-actions">
          {photo && (
            <button className="primary" onClick={analyse}>
              Analyse this photo <ArrowRight />
            </button>
          )}
          <button className={photo ? "light" : "primary"} onClick={attach}>
            <Upload />
            {photo ? "Use my own photo" : "Upload photo & keep link"}
          </button>
        </div>
        <small>Preview available for 10 minutes.</small>
      </div>
    </main>
  );
}
