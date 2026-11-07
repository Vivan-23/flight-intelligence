FROM mcr.microsoft.com/dotnet/sdk:10.0 AS build
WORKDIR /src

COPY FlightIntelligenceBackend/FlightIntelligenceBackend/FlightIntelligenceBackend.csproj FlightIntelligenceBackend/FlightIntelligenceBackend/
RUN dotnet restore FlightIntelligenceBackend/FlightIntelligenceBackend/FlightIntelligenceBackend.csproj

COPY FlightIntelligenceBackend/FlightIntelligenceBackend/ FlightIntelligenceBackend/FlightIntelligenceBackend/
RUN dotnet publish FlightIntelligenceBackend/FlightIntelligenceBackend/FlightIntelligenceBackend.csproj -c Release -o /app/publish --no-restore

FROM mcr.microsoft.com/dotnet/aspnet:10.0
WORKDIR /app
COPY --from=build /app/publish .
ENV ASPNETCORE_URLS=http://+:8080
EXPOSE 8080
ENTRYPOINT ["dotnet", "FlightIntelligenceBackend.dll"]
