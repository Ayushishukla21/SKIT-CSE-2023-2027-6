import ProductCard from './ProductCard'

/** pricingById (optional): { [productId]: pricing } passed through to each card. */
function ProductGrid({ products, pricingById }) {
  return (
    <div className="row g-3">
      {products.map((product) => (
        <div className="col-6 col-md-4 col-lg-3" key={product.id}>
          <ProductCard product={product} pricing={pricingById ? pricingById[product.id] : undefined} />
        </div>
      ))}
    </div>
  )
}

export default ProductGrid
