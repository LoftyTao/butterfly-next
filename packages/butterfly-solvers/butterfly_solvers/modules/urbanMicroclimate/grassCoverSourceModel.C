/*---------------------------------------------------------------------------*\
  =========                 |
  \\      /  F ield         | OpenFOAM: The Open Source CFD Toolbox
   \\    /   O peration     | Website:  https://openfoam.org
    \\  /    A nd           |
     \\/     M anipulation  |
\*---------------------------------------------------------------------------*/

#include "grassCoverSourceModel.H"
#include "Time.H"
#include "solarLoadMapModel.H"

Foam::solvers::grassCoverSourceModel::grassCoverSourceModel(const fvMesh& mesh)
:
    mesh_(mesh),
    patchIds_(),
    heights_(),
    leafAreaIndices_(),
    soilMoistures_(),
    cells_(),
    heatPowers_(),
    moistureMassFlows_(),
    totalHeatPower_(0),
    totalMoistureMassFlow_(0),
    active_(false),
    sourceLogged_(false)
{
    read();
}


Foam::solvers::grassCoverSourceModel::~grassCoverSourceModel()
{}


void Foam::solvers::grassCoverSourceModel::read()
{
    IOobject io
    (
        "grassProperties",
        mesh_.time().constant(),
        mesh_,
        IOobject::READ_IF_PRESENT,
        IOobject::NO_WRITE,
        false
    );

    if (!io.headerOk())
    {
        Info<< "grassModel not active: grassProperties not found" << endl;
        return;
    }

    IOdictionary dict(io);
    const word modelType = dict.lookupOrDefault<word>("grassModel", "none");

    if (modelType == "none")
    {
        Info<< "Selecting grassModel none" << endl;
        return;
    }

    if (modelType != "simpleGrass")
    {
        FatalErrorInFunction
            << "Unknown grassModel type " << modelType << nl << nl
            << "Valid grassModel types are: none simpleGrass"
            << exit(FatalError);
    }

    if (!dict.found("features"))
    {
        Info<< "Selecting grassModel " << modelType
            << " with 0 patch mapping(s)" << endl;
        return;
    }

    const dictionary& featuresDict = dict.subDict("features");
    const wordList featureNames(featuresDict.toc());

    forAll(featureNames, featurei)
    {
        const dictionary& featureDict =
            featuresDict.subDict(featureNames[featurei]);
        const wordList patchNames(featureDict.lookup("patches"));
        const scalar height = featureDict.lookupOrDefault<scalar>("height", 0.1);
        const scalar leafAreaIndex =
            featureDict.lookupOrDefault<scalar>("leafAreaIndex", 2.0);
        const scalar soilMoisture =
            featureDict.lookupOrDefault<scalar>("soilMoisture", 0.3);

        if (height <= 0 || leafAreaIndex <= 0)
        {
            FatalErrorInFunction
                << "grassProperties feature " << featureNames[featurei]
                << " must use positive height and leafAreaIndex"
                << exit(FatalError);
        }

        if (soilMoisture < 0 || soilMoisture > 1)
        {
            FatalErrorInFunction
                << "grassProperties feature " << featureNames[featurei]
                << " soilMoisture must be between 0 and 1"
                << exit(FatalError);
        }

        forAll(patchNames, patchi)
        {
            const label boundaryPatchi =
                mesh_.boundaryMesh().findIndex(patchNames[patchi]);

            if (boundaryPatchi == -1)
            {
                FatalErrorInFunction
                    << "grassProperties references missing patch "
                    << patchNames[patchi] << " for feature "
                    << featureNames[featurei]
                    << exit(FatalError);
            }

            patchIds_.append(boundaryPatchi);
            heights_.append(height);
            leafAreaIndices_.append(leafAreaIndex);
            soilMoistures_.append(soilMoisture);
        }
    }

    active_ = patchIds_.size() > 0;
    Info<< "Selecting grassModel " << modelType
        << " with " << patchIds_.size() << " patch mapping(s)" << endl;
}


Foam::scalar Foam::solvers::grassCoverSourceModel::saturationVapourPressure
(
    const scalar T
) const
{
    return exp
    (
      - 5.8002206e3/T
      + 1.3914993
      - 4.8640239e-2*T
      + 4.1764768e-5*sqr(T)
      - 1.4452093e-8*pow3(T)
      + 6.5459673*log(T)
    );
}


void Foam::solvers::grassCoverSourceModel::correct
(
    const volScalarField& T,
    const volScalarField& w,
    const volVectorField& U,
    const solarLoadMapModel& solarLoadMap
)
{
    cells_.clear();
    heatPowers_.clear();
    moistureMassFlows_.clear();
    totalHeatPower_ = 0;
    totalMoistureMassFlow_ = 0;

    if (!active_)
    {
        return;
    }

    const scalar p = 101325;
    const scalar rhoa = 1.225;
    const scalar Ra = 287.042;
    const scalar Rv = 461.524;
    const scalar rs = 200;
    const scalar lambda = 2500000;

    forAll(patchIds_, patchi)
    {
        const label boundaryPatchi = patchIds_[patchi];
        const scalar solarFlux = solarLoadMap.patchFlux(boundaryPatchi);

        if (solarFlux <= SMALL)
        {
            continue;
        }

        const fvPatch& patch = mesh_.boundary()[boundaryPatchi];
        const labelUList& faceCells = patch.faceCells();
        const scalarField& faceAreas = patch.magSf();
        const scalarField Tc = patch.patchInternalField(T);
        const scalarField wc = patch.patchInternalField(w);
        const vectorField Uc = patch.patchInternalField(U);

        forAll(faceCells, facei)
        {
            const scalar magU = max(mag(Uc[facei]), SMALL);
            const scalar ra = 131.035*sqrt(max(heights_[patchi], 0.01)/magU);
            const scalar hcm = (rhoa*Ra)/(p*Rv*(ra + rs));
            const scalar pvsat = saturationVapourPressure(Tc[facei]);
            const scalar wCell = max(wc[facei], scalar(0));
            const scalar pv = p*wCell/(Ra/Rv + wCell);
            const scalar evap =
                soilMoistures_[patchi]*hcm*max(pvsat - pv, scalar(0));
            const scalar massFlow =
                0.5*evap*leafAreaIndices_[patchi]*faceAreas[facei];
            const scalar heatPower = -lambda*massFlow;

            cells_.append(faceCells[facei]);
            moistureMassFlows_.append(massFlow);
            heatPowers_.append(heatPower);
            totalMoistureMassFlow_ += massFlow;
            totalHeatPower_ += heatPower;
        }
    }
}


void Foam::solvers::grassCoverSourceModel::addEnergySup
(
    fvScalarMatrix& eqn
) const
{
    if (!active_ || cells_.empty())
    {
        return;
    }

    if (!sourceLogged_)
    {
        Info<< "Applying grassCoverModel source terms with latent power "
            << totalHeatPower_ << " W and moisture source "
            << totalMoistureMassFlow_ << " kg/s" << endl;
        sourceLogged_ = true;
    }

    scalarField& eqnSource = eqn.source();
    forAll(cells_, i)
    {
        eqnSource[cells_[i]] += heatPowers_[i];
    }
}


void Foam::solvers::grassCoverSourceModel::addMoistureSup
(
    fvScalarMatrix& eqn
) const
{
    if (!active_ || cells_.empty())
    {
        return;
    }

    scalarField& eqnSource = eqn.source();
    forAll(cells_, i)
    {
        eqnSource[cells_[i]] += moistureMassFlows_[i];
    }
}


// ************************************************************************* //
