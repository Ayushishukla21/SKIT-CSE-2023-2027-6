\# SmartCart AI – Frontend Integration Notes



**Contributor:** Abhay Singh

**Module:** React Frontend and API Integration

**Project:** SmartCart AI

**Status:** Integration documentation



\## 1. Frontend Responsibilities



The frontend is responsible for presenting grocery products and comparison results through a user-friendly React interface.



Key responsibilities:

\- Display product listings and product information.

\- Support product search and category filtering.

\- Show platform-wise grocery price comparisons.

\- Display offers and product availability.

\- Handle loading, empty and error states.

\- Clearly identify demonstration data.



\## 2. Backend Communication



The frontend communicates with the Flask REST API using HTTP GET requests.



Local development configuration:



\- Backend URL: `http://localhost:5000`

\- API prefix: `/api`

\- Frontend development server: Vite

\- Data format: JSON



The API base URL should be configurable through environment variables rather than hardcoded across components.



\## 3. Core API Integration



The API contract defines these frontend service functions:



| Function | Endpoint |

|---|---|

| getHealth() | GET /api/health |

| getProducts() | GET /api/products |

| getProductById(id) | GET /api/products/{id} |

| searchProducts(query) | GET /api/products/search |

| compareProduct(id) | GET /api/products/{id}/compare |



The API service layer should handle HTTP responses and expose consistent results to frontend pages.



\## 4. Price Comparison Interface



The comparison interface should present:

\- Product name and pack size.

\- Blinkit, Zepto, Instamart and Flipkart Minutes.

\- Platform-wise listed prices.

\- Product availability.

\- Applicable offer information.

\- Lowest price and best platform.

\- Potential savings when comparison values are available.



The backend response is the source of truth for comparison summaries and platform ordering. The frontend should not independently recalculate these values.



\## 5. Data Handling Rules



\- Display prices using the INR currency symbol.

\- Treat unavailable prices as unavailable, not as zero.

\- Handle null product images using a placeholder.

\- Do not subtract offer discounts from the returned price again.

\- Preserve the API's snake\_case response fields.

\- Display a Demo Data indicator whenever the response identifies its source as demo.



\## 6. UI States



| State | Expected behaviour |

|---|---|

| Loading | Show a loading indicator |

| Empty results | Display an appropriate empty state |

| API error | Show a readable error message |

| Network failure | Provide a retry option |

| Unavailable product | Show availability information |

| Demo response | Display a demo-data indicator |



\## 7. Integration and Testing Checklist



\- \[ ] Verify the API base URL.

\- \[ ] Verify product listing and search integration.

\- \[ ] Verify product detail retrieval.

\- \[ ] Verify comparison response rendering.

\- \[ ] Check unavailable platform handling.

\- \[ ] Check null values and missing product images.

\- \[ ] Check loading, empty and error states.

\- \[ ] Verify demo-data labelling.

\- \[ ] Run frontend tests.

\- \[ ] Verify integration against the current backend API.



\## 8. Documentation and Maintenance



The API contract is the reference for frontend-backend communication. Any new endpoint or response-field change should be checked against the current backend implementation and documented through the agreed team integration process.



This document records the frontend integration responsibilities and verification checklist. It does not claim that every listed item has been implemented or tested.

</
