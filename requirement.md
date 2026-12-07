Build a working POC application called Smart Fridge AI Agent.

The objective is to demonstrate an autonomous AI agent that monitors physical inventory using a mobile camera, identifies Coca-Cola bottles using a multimodal AI model, and initiates grocery replenishment through Swiggy Instamart MCP.

Technology stack:
- React + Vite frontend
- Python FastAPI backend
- Gemini Flash or OpenAI vision-capable model
- Python MCP SDK
- SQLite for inventory and order state

Requirements:

1. Create a mobile-friendly /camera route that accesses the mobile camera using getUserMedia and captures an image every 10 seconds. Send images to the backend.

2. Integrate an AI vision model to identify Coca-Cola bottles and return product name, quantity, confidence score and image visibility as structured JSON.

3. Create an inventory monitoring engine. The default target inventory is 3 bottles, and the reorder threshold is 1 bottle. Both values should be configurable.

4. Trigger replenishment only after three consecutive valid low-stock detections.

5. Calculate the required order quantity as target inventory minus current inventory.

6. Integrate the official Swiggy Instamart MCP endpoint:
https://mcp.swiggy.com/im

7. Implement OAuth authentication and dynamically discover available MCP tools. Retrieve the saved delivery address, search for Coca-Cola, identify the configured bottle size, add the required quantity to the cart and retrieve the total price.

8. Display the cart, delivery address and available payment methods. Obtain explicit user confirmation before checkout, following Swiggy's requirements.

9. Implement duplicate-order prevention, pending-order state, maximum order value, error handling and order tracking. Never automatically retry an ambiguous checkout failure.

10. Create a modern dashboard containing:
- Mobile camera preview
- Detected products
- Current inventory
- Reorder threshold
- Target inventory
- Agent activity logs
- Swiggy MCP connection status
- Cart and order status
- Start and stop monitoring controls

11. Provide two execution modes:
- Simulation mode with mock commerce responses and no actual purchases.
- Live mode with authenticated Swiggy MCP integration.

12. Include .env.example, dependency files, setup instructions and a README.

Keep the implementation lightweight. Do not introduce unnecessary agent frameworks, vector databases or custom model training.

Refer to the official documentation before implementing MCP tool calls:
https://mcp.swiggy.com/builders/docs/

Prioritize a functional end-to-end demo that can be completed within three hours. Start by implementing camera capture and vision detection, then integrate inventory monitoring and Swiggy MCP.